import axios from "axios";
import { env } from "../config/env.js";
import { ApiError } from "./ApiError.js";

const aiHttpClient = axios.create({
  baseURL: env.aiServiceUrl,
  timeout: env.aiServiceTimeoutMs,
  headers: {
    "Content-Type": "application/json",
  },
});

const NETWORK_DOWN_CODES = new Set([
  "ECONNREFUSED",
  "ENOTFOUND",
  "ECONNRESET",
  "EAI_AGAIN",
  "EHOSTUNREACH",
]);

function mapAiServiceError(error) {
  // Axios timeout (client-side) or upstream 504
  if (
    error.code === "ECONNABORTED" ||
    error.code === "ETIMEDOUT" ||
    error.response?.status === 504
  ) {
    return new ApiError(504, "AI service timed out. Please try again.");
  }

  // Python service unreachable / not running
  if (!error.response && NETWORK_DOWN_CODES.has(error.code)) {
    return new ApiError(
      503,
      "AI service is currently unavailable. Please try again later."
    );
  }

  // Any 4xx/5xx from Python (e.g., 401 wrong key, 422 validation, 502 error)
  if (error.response) {
    return new ApiError(502, "AI service failed to process the request.");
  }

  return new ApiError(
    503,
    "AI service is currently unavailable. Please try again later."
  );
}

function getInternalHeaders() {
  if (!env.aiServiceKey) {
    throw new ApiError(502, "AI service is not configured on the backend");
  }
  return {
    "X-Internal-Key": env.aiServiceKey,
  };
}

/**
 * Call the Python AI service via POST and map transport/HTTP errors to clean ApiErrors.
 */
export async function postToAiService(path, payload) {
  const headers = getInternalHeaders();

  try {
    const response = await aiHttpClient.post(path, payload, { headers });
    return response.data;
  } catch (error) {
    throw mapAiServiceError(error);
  }
}

/**
 * Call the Python AI service via DELETE and map transport/HTTP errors to clean ApiErrors.
 */
export async function deleteFromAiService(path, params = {}) {
  const headers = getInternalHeaders();

  try {
    const response = await aiHttpClient.delete(path, { headers, params });
    return response.data;
  } catch (error) {
    throw mapAiServiceError(error);
  }
}
