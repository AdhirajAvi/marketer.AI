import { Brand } from "../models/Brand.js";
import { Campaign } from "../models/Campaign.js";
import { GeneratedPost } from "../models/GeneratedPost.js";
import {
  deleteBrandData,
  ingestBrandData,
} from "../services/generationService.js";
import { ApiError } from "../utils/ApiError.js";

const ALLOWED_BRAND_FIELDS = [
  "brandName",
  "description",
  "industry",
  "targetAudience",
  "tone",
  "writingStyle",
  "preferredCTA",
  "avoidWords",
  "guidelines",
  "previousPosts",
];

// Whitelist fields to prevent mass assignment (e.g., overwriting userId)
const pickAllowedFields = (body) => {
  const result = {};
  for (const field of ALLOWED_BRAND_FIELDS) {
    if (body[field] !== undefined) {
      result[field] = body[field];
    }
  }
  return result;
};

export const createBrand = async (req, res, next) => {
  try {
    const brandData = pickAllowedFields(req.body);
    brandData.userId = req.user._id;

    const brand = await Brand.create(brandData);

    let warning;
    try {
      await ingestBrandData(brand);
    } catch (ragError) {
      console.warn(
        "RAG ingest failed on brand create:",
        ragError.statusCode || ragError.name
      );
      warning =
        "Brand saved, but brand voice indexing failed. Generation may miss brand examples until re-saved.";
    }

    const body = {
      success: true,
      message: "Brand created successfully",
      data: { brand },
    };
    if (warning) body.warning = warning;

    res.status(201).json(body);
  } catch (error) {
    next(error);
  }
};

export const getBrands = async (req, res, next) => {
  try {
    const brands = await Brand.find({ userId: req.user._id }).sort({
      createdAt: -1,
    });

    res.status(200).json({
      success: true,
      count: brands.length,
      data: { brands },
    });
  } catch (error) {
    next(error);
  }
};

export const getBrandById = async (req, res, next) => {
  try {
    const brand = await Brand.findOne({
      _id: req.params.id,
      userId: req.user._id,
    });

    if (!brand) {
      throw new ApiError(404, "Brand not found");
    }

    res.status(200).json({
      success: true,
      data: { brand },
    });
  } catch (error) {
    next(error);
  }
};

export const updateBrand = async (req, res, next) => {
  try {
    const updates = pickAllowedFields(req.body);

    const brand = await Brand.findOneAndUpdate(
      { _id: req.params.id, userId: req.user._id },
      { $set: updates },
      { new: true, runValidators: true }
    );

    if (!brand) {
      throw new ApiError(404, "Brand not found");
    }

    let warning;
    const ragFieldsChanged =
      updates.guidelines !== undefined || updates.previousPosts !== undefined;
    if (ragFieldsChanged) {
      try {
        await ingestBrandData(brand);
      } catch (ragError) {
        console.warn(
          "RAG ingest failed on brand update:",
          ragError.statusCode || ragError.name
        );
        warning =
          "Brand updated, but brand voice re-indexing failed. Generation may use stale examples until re-saved.";
      }
    }

    const body = {
      success: true,
      message: "Brand updated successfully",
      data: { brand },
    };
    if (warning) body.warning = warning;

    res.status(200).json(body);
  } catch (error) {
    next(error);
  }
};

export const deleteBrand = async (req, res, next) => {
  try {
    const brand = await Brand.findOneAndDelete({
      _id: req.params.id,
      userId: req.user._id,
    });

    if (!brand) {
      throw new ApiError(404, "Brand not found");
    }

    // Cascade delete associated campaigns and generated posts
    await Promise.all([
      Campaign.deleteMany({ brandId: brand._id, userId: req.user._id }),
      GeneratedPost.deleteMany({ brandId: brand._id, userId: req.user._id }),
    ]);

    let warning;
    try {
      await deleteBrandData(brand._id);
    } catch (ragError) {
      console.warn(
        "RAG delete failed on brand delete:",
        ragError.statusCode || ragError.name
      );
      warning =
        "Brand deleted, but vector store cleanup failed. Stale vectors may remain.";
    }

    const body = {
      success: true,
      message: "Brand deleted successfully",
    };
    if (warning) body.warning = warning;

    res.status(200).json(body);
  } catch (error) {
    next(error);
  }
};
