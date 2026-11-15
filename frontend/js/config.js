const CONFIG = {
    API_BASE_URL: '',

    ENDPOINTS: {
        ANALYZE: '/get_result',
        ANALYZE_V1: '/v1/analyze',
        EXPLAIN_V1: '/v1/explain',
        STANDARDS_V1: '/v1/standards'
    },

    // Fast timeout for v1 analyze (instant recommendations)
    TIMEOUT_MS: 30000,
    // Dedicated timeout for cold Ollama progressive explanation
    EXPLAIN_TIMEOUT_MS: 120000
};

window.CONFIG = CONFIG;
