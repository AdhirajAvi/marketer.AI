import { Brand } from "../models/Brand.js";
import { Campaign } from "../models/Campaign.js";
import { GeneratedPost } from "../models/GeneratedPost.js";
import { ApiError } from "../utils/ApiError.js";

export const createCampaign = async (req, res, next) => {
  try {
    const { brandId, title, blogContent } = req.body;

    // Ensure the referenced brand exists and belongs to the authenticated user
    const brand = await Brand.findOne({ _id: brandId, userId: req.user._id });
    if (!brand) {
      throw new ApiError(404, "Brand not found");
    }

    const campaign = await Campaign.create({
      userId: req.user._id,
      brandId: brand._id,
      title,
      blogContent,
    });

    res.status(201).json({
      success: true,
      message: "Campaign created successfully",
      data: { campaign },
    });
  } catch (error) {
    next(error);
  }
};

export const getCampaigns = async (req, res, next) => {
  try {
    const campaigns = await Campaign.find({ userId: req.user._id })
      .populate("brandId", "brandName industry")
      .sort({ createdAt: -1 });

    res.status(200).json({
      success: true,
      count: campaigns.length,
      data: { campaigns },
    });
  } catch (error) {
    next(error);
  }
};

export const getCampaignById = async (req, res, next) => {
  try {
    const campaign = await Campaign.findOne({
      _id: req.params.id,
      userId: req.user._id,
    }).populate("brandId", "brandName industry");

    if (!campaign) {
      throw new ApiError(404, "Campaign not found");
    }

    res.status(200).json({
      success: true,
      data: { campaign },
    });
  } catch (error) {
    next(error);
  }
};

export const deleteCampaign = async (req, res, next) => {
  try {
    const campaign = await Campaign.findOneAndDelete({
      _id: req.params.id,
      userId: req.user._id,
    });

    if (!campaign) {
      throw new ApiError(404, "Campaign not found");
    }

    // Cascade delete generated posts belonging to this campaign
    await GeneratedPost.deleteMany({
      campaignId: campaign._id,
      userId: req.user._id,
    });

    res.status(200).json({
      success: true,
      message: "Campaign deleted successfully",
    });
  } catch (error) {
    next(error);
  }
};
