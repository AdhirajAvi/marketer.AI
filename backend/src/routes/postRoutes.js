import { Router } from "express";
import {
  getPostById,
  regeneratePost,
  updatePost,
  updatePostStatus,
} from "../controllers/postController.js";
import { protect } from "../middleware/auth.js";
import { validate } from "../middleware/validate.js";
import {
  postIdValidator,
  regeneratePostValidator,
  updatePostStatusValidator,
  updatePostValidator,
} from "../validators/postValidators.js";

const router = Router();

// All post endpoints require an authenticated user
router.use(protect);

router.get("/:id", postIdValidator, validate, getPostById);
router.put("/:id", postIdValidator, updatePostValidator, validate, updatePost);
router.patch(
  "/:id/status",
  postIdValidator,
  updatePostStatusValidator,
  validate,
  updatePostStatus
);
router.post(
  "/:id/regenerate",
  postIdValidator,
  regeneratePostValidator,
  validate,
  regeneratePost
);

export default router;
