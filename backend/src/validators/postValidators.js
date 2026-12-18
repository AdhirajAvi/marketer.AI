import { body, param } from "express-validator";
import { POST_STATUSES } from "../models/GeneratedPost.js";

export const postIdValidator = [
  param("id").isMongoId().withMessage("Invalid post ID"),
];

export const updatePostValidator = [
  body("content")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("Post content cannot be empty")
    .isLength({ max: 5000 })
    .withMessage("Post content cannot exceed 5000 characters"),
  body("cta")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("CTA cannot be empty")
    .isLength({ max: 300 })
    .withMessage("CTA cannot exceed 300 characters"),
  body("hashtags")
    .optional()
    .isArray({ max: 30 })
    .withMessage("hashtags must be an array of at most 30 items"),
  body("hashtags.*")
    .optional()
    .isString()
    .withMessage("Each hashtag must be a string")
    .trim()
    .isLength({ min: 1, max: 100 })
    .withMessage("Each hashtag must be 1 to 100 characters"),
];

export const updatePostStatusValidator = [
  body("status")
    .trim()
    .notEmpty()
    .withMessage("Status is required")
    .isIn(POST_STATUSES)
    .withMessage("Status must be pending, approved, or rejected"),
];

export const regeneratePostValidator = [
  body("instruction")
    .optional()
    .isString()
    .withMessage("instruction must be a string")
    .trim()
    .isLength({ max: 500 })
    .withMessage("instruction cannot exceed 500 characters"),
];
