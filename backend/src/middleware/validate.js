import { validationResult } from "express-validator";
import { ApiError } from "../utils/ApiError.js";

/**
 * Collect express-validator errors and forward a structured 400 ApiError.
 */
export const validate = (req, _res, next) => {
  const result = validationResult(req);

  if (!result.isEmpty()) {
    const errors = result.array().map((err) => ({
      field: err.path,
      message: err.msg,
    }));
    return next(new ApiError(400, "Validation failed", errors));
  }

  return next();
};
