const DEFAULT_MODEL_NAME = 'xgboost';
const MODEL_API_BASE_URLS = {
  xgboost: (import.meta.env.VITE_XGBOOST_API_BASE_URL
    || 'https://xgboost-evmodel-production.up.railway.app').replace(/\/+$/, ''),
  catboost: (import.meta.env.VITE_CATBOOST_API_BASE_URL
    || 'https://catboost-evmodel-production.up.railway.app').replace(/\/+$/, ''),
};

export function getModelApiBaseUrl(modelName = DEFAULT_MODEL_NAME) {
  const baseUrl = MODEL_API_BASE_URLS[modelName];
  if (!baseUrl) {
    throw new Error(`Model '${modelName}' tidak memiliki URL API yang dikonfigurasi.`);
  }
  return baseUrl;
}

function getModelApiUrl(modelName, path) {
  return `${getModelApiBaseUrl(modelName)}${path}`;
}

async function readResponse(response) {
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return response.json();
  }
  return response.text();
}

function getApiErrorMessage(detail, fallback) {
  if (typeof detail === 'string') return detail;
  if (!detail || typeof detail !== 'object') return fallback;

  const message = detail.message || fallback;
  const fieldErrors = Array.isArray(detail.errors)
    ? detail.errors
      .map((error) => `${error.field || 'Input'}: ${error.message || 'nilai tidak valid'}`)
      .join('\n')
    : '';
  return fieldErrors ? `${message}\n${fieldErrors}` : message;
}

/**
 * Memeriksa status root API.
 */
export async function getHealth(modelName = DEFAULT_MODEL_NAME) {
  const modelNames = modelName === 'ensemble' ? ['xgboost', 'catboost'] : [modelName];
  const responses = await Promise.all(modelNames.map(async (name) => {
    const response = await fetch(getModelApiUrl(name, '/'), {
      headers: { 'Accept': 'application/json' },
    });
    if (!response.ok) {
      throw new Error(`Health check for ${name} failed with status ${response.status}`);
    }
    return [name, await readResponse(response)];
  }));
  return modelNames.length === 1 ? responses[0][1] : Object.fromEntries(responses);
}

/**
 * Memeriksa status kesehatan server backend dan ketersediaan model.
 */
export async function getHealthDetail(modelName = DEFAULT_MODEL_NAME) {
  const response = await fetch(getModelApiUrl(modelName, '/health'), {
    headers: { 'Accept': 'application/json' },
  });
  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }
  return readResponse(response);
}

/**
 * Mendapatkan daftar model machine learning yang didukung dan status ketersediaannya.
 * Response: { models: [{name, display_name, available, holdout_metrics}], artifact: {...} }
 */
export async function getModels(modelName = DEFAULT_MODEL_NAME) {
  const response = await fetch(getModelApiUrl(modelName, '/models'), {
    headers: { 'Accept': 'application/json' },
  });
  if (!response.ok) {
    throw new Error(`Failed to fetch models with status ${response.status}`);
  }
  return response.json();
}

/**
 * Mendapatkan skema fitur input untuk formulir prediksi dari backend.
 */
export async function getFeatures(modelName = DEFAULT_MODEL_NAME) {
  const response = await fetch(getModelApiUrl(modelName, '/features'), {
    headers: { 'Accept': 'application/json' },
  });
  if (!response.ok) {
    throw new Error(`Failed to fetch features with status ${response.status}`);
  }
  return response.json();
}

/**
 * Mengirimkan fitur ke model untuk mendapatkan hasil prediksi.
 * @param {string} modelName - 'xgboost' | 'catboost' | 'ensemble'
 * @param {object} features  - 13 fitur sesuai kontrak API (Customer schema)
 * @returns {{ model_name, prediction, prediction_label, probability, threshold, models? }}
 */
export async function postPredict(modelName, features) {
  const validModels = ['xgboost', 'catboost', 'ensemble'];
  if (!validModels.includes(modelName)) {
    throw new Error(`Model '${modelName}' tidak dikenal. Pilihan: ${validModels.join(', ')}.`);
  }

  if (modelName === 'ensemble') {
    const [xgboost, catboost] = await Promise.all([
      postPredict('xgboost', features),
      postPredict('catboost', features),
    ]);
    const probability = (xgboost.probability + catboost.probability) / 2;
    const threshold = (xgboost.threshold + catboost.threshold) / 2;
    const prediction = Number(probability >= threshold);

    return {
      model_name: 'ensemble',
      prediction,
      prediction_label: prediction === 1 ? 'Yes' : 'No',
      probability,
      threshold,
      models: [xgboost, catboost],
    };
  }

  const apiBaseUrl = getModelApiBaseUrl(modelName);
  let response;
  try {
    response = await fetch(`${apiBaseUrl}/predict`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      // API mengharapkan { model_name, features } bukan langsung fitur
      body: JSON.stringify({ model_name: modelName, features }),
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Tidak dapat menghubungi API ${modelName} di ${apiBaseUrl}. Periksa koneksi dan pastikan CORS FastAPI mengizinkan origin frontend.`,
      );
    }
    throw error;
  }

  const result = await readResponse(response);
  if (!response.ok) {
    const err = new Error(getApiErrorMessage(result?.detail, 'Terjadi kesalahan saat memproses prediksi.'));
    err.status = response.status;
    throw err;
  }

  return result;
}

/**
 * Mengambil data evaluasi dashboard statis dari public/data/dashboard.json.
 * Memungkinkan dashboard tetap berfungsi saat backend prediksi belum aktif.
 */
export async function getDashboardData() {
  const response = await fetch('/data/dashboard.json', {
    headers: { 'Accept': 'application/json' },
  });
  if (!response.ok) {
    throw new Error('Gagal memuat data dashboard lokal.');
  }
  return response.json();
}

