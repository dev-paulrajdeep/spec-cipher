class ApiClient {
    constructor(baseUrl) {
        this.baseUrl = baseUrl.replace(/\/+$/, '');
    }

    async _fetchWithTimeout(
        url,
        options = {},
        timeoutMs = CONFIG.TIMEOUT_MS
    ) {
        const controller = new AbortController();

        const timeout = setTimeout(() => {
            controller.abort();
        }, timeoutMs);

        try {
            const response = await fetch(url, {
                ...options,
                signal: controller.signal
            });

            const contentType =
                response.headers.get('content-type') || '';
            let payload = null;
            if (contentType.includes('application/json')) {
                try {
                    payload = await response.json();
                } catch {
                    payload = null;
                }
            }

            if (!response.ok) {
                let message =
                    `Request failed with status ${response.status}`;
                if (payload?.message) {
                    message = payload.message;
                } else if (payload?.error) {
                    message = payload.error;
                }
                const error = new Error(message);
                error.resultState = payload?.result_state || null;
                error.status = response.status;
                throw error;
            }

            if (payload !== null) {
                return payload;
            }

            return await response.text();

        } catch (error) {
            if (error.name === 'AbortError') {
                const timeoutError = new Error(
                    'Request timed out. Please try again.'
                );
                timeoutError.resultState = 'dependency_unavailable';
                throw timeoutError;
            }

            throw error;

        } finally {
            clearTimeout(timeout);
        }
    }

    async analyzeSpecification(userInput) {
        try {
            return await this.analyzeSpecificationV1(userInput);
        } catch (error) {
            if (![404, 405].includes(error.status)) {
                throw error;
            }
            console.warn('V1 analyze failed, attempting legacy endpoint fallback:', error);
            return await this.analyzeSpecificationLegacy(userInput);
        }
    }

    async analyzeSpecificationV1(userInput) {
        const url = `${this.baseUrl}${CONFIG.ENDPOINTS.ANALYZE_V1 || '/v1/analyze'}`;
        const payload = { requirement: userInput };
        const res = await this._fetchWithTimeout(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            },
            body: JSON.stringify(payload)
        }, CONFIG.ANALYZE_TIMEOUT_MS || 90000);

        if (res && res.result_state) {
            res.status = 'success';
            res.user_input = userInput;
            if (Array.isArray(res.recommendations)) {
                res.recommendations = res.recommendations.map((r) => {
                    const primaryEvidence = Array.isArray(r.evidence) && r.evidence.length > 0 ? r.evidence[0] : {};
                    return {
                        ...r,
                        is_code: r.is_code || r.standard_id?.code || r.standard_number,
                        standard_number: r.standard_number || r.standard_id?.code || r.is_code,
                        final_score: r.final_score ?? r.relevance ?? r.score,
                        score: r.score ?? r.final_score ?? r.relevance,
                        confidence: r.confidence || { level: 'MEDIUM', reasons: [] },
                        source: {
                            source_file: primaryEvidence.source_file || null,
                            page_start: primaryEvidence.absolute_page_start ?? primaryEvidence.page_start ?? null,
                            page_end: primaryEvidence.absolute_page_end ?? primaryEvidence.page_end ?? null
                        },
                        source_evidence: {
                            document_title: r.title,
                            exact_text: primaryEvidence.text || '',
                            relevance_explanation: 'Standard verified against requirements'
                        },
                        explanation_mode: 'pending'
                    };
                });
            }
        }
        return res;
    }

    async analyzeSpecificationLegacy(userInput) {
        const url = `${this.baseUrl}${CONFIG.ENDPOINTS.ANALYZE}`;
        const payload = { user_input: userInput };
        return await this._fetchWithTimeout(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            },
            body: JSON.stringify(payload)
        });
    }

    async explainV1(requirement, standardId, evidenceChunkIds = []) {
        const url = `${this.baseUrl}${CONFIG.ENDPOINTS.EXPLAIN_V1 || '/v1/explain'}`;
        const payload = {
            requirement: requirement,
            standard_id: typeof standardId === 'object' ? standardId?.code : standardId,
            evidence: evidenceChunkIds
        };
        return await this._fetchWithTimeout(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            },
            body: JSON.stringify(payload)
        }, CONFIG.EXPLAIN_TIMEOUT_MS || 120000);
    }
}

window.apiClient =
    new ApiClient(CONFIG.API_BASE_URL);
