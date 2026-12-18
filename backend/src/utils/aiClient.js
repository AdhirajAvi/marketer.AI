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

/**
 * Call the Python AI service and map transport/HTTP errors to clean ApiErrors.
 */
export async function postToAiService(path, payload) {
  if (!env.aiServiceKey) {
    throw new ApiError(502, "AI service is not configured on the backend");
  }

  try {
    const response = await aiHttpClient.post(path, payload, {
      headers: {
        "X-Internal-Key": env.aiServiceKey,
      },
    });
    return response.data;
  } catch (error) {
    // Axios timeout (client-side) or upstream 504
    if (
      error.code === "ECONNABORTED" ||
      error.code === "ETIMEDOUT" ||
      error.response?.status === 504
    ) {
      throw new ApiError(504, "AI service timed out. Please try again.");
    }

    // Python service unreachable / not running
    if (!error.response && NETWORK_DOWN_CODES.has(error.code)) {
      throw new ApiError(
        503,
        "AI service is currently unavailable. Please try again later."
      );
    }

    // Any 4xx/5xx from Python (e.g., 401 wrong key, 422 validation, 502 Gemini error)
    if (error.response) {
      throw new ApiError(502, "AI service failed to process the request.");
    }

    throw new ApiError(
      503,
      "AI service is currently unavailable. Please try again later."
    );
  }
}
