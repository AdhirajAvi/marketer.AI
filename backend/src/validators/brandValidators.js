import { body, param } from "express-validator";
import { PLATFORMS } from "../models/Brand.js";

const isNonEmptyStringArray = (arr) =>
  Array.isArray(arr) &&
  arr.length > 0 &&
  arr.every((item) => typeof item === "string" && item.trim().length > 0);

const isStringArray = (arr) =>
  Array.isArray(arr) && arr.every((item) => typeof item === "string");

export const brandIdValidator = [
  param("id").isMongoId().withMessage("Invalid brand ID"),
];

export const createBrandValidator = [
  body("brandName")
    .trim()
    .notEmpty()
    .withMessage("Brand name is required")
    .isLength({ max: 120 })
    .withMessage("Brand name cannot exceed 120 characters"),
  body("description")
    .trim()
    .notEmpty()
    .withMessage("Brand description is required")
    .isLength({ max: 2000 })
    .withMessage("Description cannot exceed 2000 characters"),
  body("industry")
    .trim()
    .notEmpty()
    .withMessage("Industry is required")
    .isLength({ max: 120 })
    .withMessage("Industry cannot exceed 120 characters"),
  body("targetAudience")
    .trim()
    .notEmpty()
    .withMessage("Target audience is required")
    .isLength({ max: 500 })
    .withMessage("Target audience cannot exceed 500 characters"),
  body("tone")
    .custom(isNonEmptyStringArray)
    .withMessage("tone must be a non-empty array of strings"),
  body("writingStyle")
    .trim()
    .notEmpty()
    .withMessage("Writing style is required")
    .isLength({ max: 500 })
    .withMessage("Writing style cannot exceed 500 characters"),
  body("preferredCTA")
    .custom(isNonEmptyStringArray)
    .withMessage("preferredCTA must be a non-empty array of strings"),
  body("avoidWords")
    .optional()
    .custom(isStringArray)
    .withMessage("avoidWords must be an array of strings"),
  body("guidelines")
    .optional()
    .isString()
    .withMessage("guidelines must be a string"),
  body("previousPosts")
    .optional()
    .isArray()
    .withMessage("previousPosts must be an array"),
  body("previousPosts.*.platform")
    .optional()
    .isIn(PLATFORMS)
    .withMessage(`platform must be one of: ${PLATFORMS.join(", ")}`),
  body("previousPosts.*.content")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("Each previous post must have non-empty content"),
];

export const updateBrandValidator = [
  body("brandName")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("Brand name cannot be empty")
    .isLength({ max: 120 })
    .withMessage("Brand name cannot exceed 120 characters"),
  body("description")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("Description cannot be empty")
    .isLength({ max: 2000 })
    .withMessage("Description cannot exceed 2000 characters"),
  body("industry")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("Industry cannot be empty")
    .isLength({ max: 120 })
    .withMessage("Industry cannot exceed 120 characters"),
  body("targetAudience")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("Target audience cannot be empty")
    .isLength({ max: 500 })
    .withMessage("Target audience cannot exceed 500 characters"),
  body("tone")
    .optional()
    .custom(isNonEmptyStringArray)
    .withMessage("tone must be a non-empty array of strings"),
  body("writingStyle")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("Writing style cannot be empty")
    .isLength({ max: 500 })
    .withMessage("Writing style cannot exceed 500 characters"),
  body("preferredCTA")
    .optional()
    .custom(isNonEmptyStringArray)
    .withMessage("preferredCTA must be a non-empty array of strings"),
  body("avoidWords")
    .optional()
    .custom(isStringArray)
    .withMessage("avoidWords must be an array of strings"),
  body("guidelines")
    .optional()
    .isString()
    .withMessage("guidelines must be a string"),
  body("previousPosts")
    .optional()
    .isArray()
    .withMessage("previousPosts must be an array"),
  body("previousPosts.*.platform")
    .optional()
    .isIn(PLATFORMS)
    .withMessage(`platform must be one of: ${PLATFORMS.join(", ")}`),
  body("previousPosts.*.content")
    .optional()
    .trim()
    .notEmpty()
    .withMessage("Each previous post must have non-empty content"),
];
