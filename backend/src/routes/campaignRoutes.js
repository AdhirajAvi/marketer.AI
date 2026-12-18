import { Router } from "express";
import {
  createCampaign,
  deleteCampaign,
  generateCampaignPosts,
  getCampaignById,
  getCampaignPosts,
  getCampaigns,
} from "../controllers/campaignController.js";
import { protect } from "../middleware/auth.js";
import { validate } from "../middleware/validate.js";
import {
  campaignIdValidator,
  createCampaignValidator,
} from "../validators/campaignValidators.js";

const router = Router();

// All campaign endpoints require an authenticated user
router.use(protect);

router.post("/", createCampaignValidator, validate, createCampaign);
router.get("/", getCampaigns);
router.get("/:id", campaignIdValidator, validate, getCampaignById);
router.delete("/:id", campaignIdValidator, validate, deleteCampaign);
router.post("/:id/generate", campaignIdValidator, validate, generateCampaignPosts);
router.get("/:id/posts", campaignIdValidator, validate, getCampaignPosts);

export default router;
