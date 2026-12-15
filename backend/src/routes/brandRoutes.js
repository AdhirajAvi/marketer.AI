import { Router } from "express";
import {
  createBrand,
  deleteBrand,
  getBrandById,
  getBrands,
  updateBrand,
} from "../controllers/brandController.js";
import { protect } from "../middleware/auth.js";
import { validate } from "../middleware/validate.js";
import {
  brandIdValidator,
  createBrandValidator,
  updateBrandValidator,
} from "../validators/brandValidators.js";

const router = Router();

// All brand endpoints require an authenticated user
router.use(protect);

router.post("/", createBrandValidator, validate, createBrand);
router.get("/", getBrands);
router.get("/:id", brandIdValidator, validate, getBrandById);
router.put("/:id", brandIdValidator, updateBrandValidator, validate, updateBrand);
router.delete("/:id", brandIdValidator, validate, deleteBrand);

export default router;
