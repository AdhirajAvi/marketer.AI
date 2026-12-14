/**
 * Custom error class for operational HTTP errors with a status code
 * and optional validation error details.
 */
export class ApiError extends Error {
  constructor(statusCode, message, errors = null) {
    super(message);
    this.statusCode = statusCode;
    this.errors = errors;
  }
}
