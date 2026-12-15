import { Brand } from "../models/Brand.js";
import { Campaign } from "../models/Campaign.js";
import { GeneratedPost } from "../models/GeneratedPost.js";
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

    res.status(201).json({
      success: true,
      message: "Brand created successfully",
      data: { brand },
    });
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

    res.status(200).json({
      success: true,
      message: "Brand updated successfully",
      data: { brand },
    });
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

    res.status(200).json({
      success: true,
      message: "Brand deleted successfully",
    });
  } catch (error) {
    next(error);
  }
};
