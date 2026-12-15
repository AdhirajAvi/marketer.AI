import { body, param } from "express-validator";

export const campaignIdValidator = [
  param("id").isMongoId().withMessage("Invalid campaign ID"),
];

export const createCampaignValidator = [
  body("brandId")
    .notEmpty()
    .withMessage("brandId is required")
    .isMongoId()
    .withMessage("brandId must be a valid MongoDB ID"),
  body("title")
    .trim()
    .notEmpty()
    .withMessage("Campaign title is required")
    .isLength({ max: 200 })
    .withMessage("Title cannot exceed 200 characters"),
  body("blogContent")
    .trim()
    .notEmpty()
    .withMessage("Blog content is required"),
];
