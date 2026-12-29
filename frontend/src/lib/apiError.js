// Safe metadata for UI error handling. Never attach request bodies or tokens.
export class ApiError extends Error {
  constructor(message, { status = null, code = 'http', conflicts = [] } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.conflicts = conflicts;
  }
}
