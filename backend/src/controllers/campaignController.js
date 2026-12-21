import { Brand } from "../models/Brand.js";
import { Campaign } from "../models/Campaign.js";
import { GeneratedPost } from "../models/GeneratedPost.js";
import {
  deleteBrandData,
  generatePostsForCampaign,
} from "../services/generationService.js";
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

    let warning;
    try {
      await deleteBrandData(campaign.brandId, {
        campaignId: String(campaign._id),
      });
    } catch (ragError) {
      console.warn(
        "RAG delete failed on campaign delete:",
        ragError.statusCode || ragError.name
      );
      warning =
        "Campaign deleted, but vector store cleanup failed for its approved posts.";
    }

    const body = {
      success: true,
      message: "Campaign deleted successfully",
    };
    if (warning) body.warning = warning;

    res.status(200).json(body);
  } catch (error) {
    next(error);
  }
};

export const generateCampaignPosts = async (req, res, next) => {
  try {
    // Verify campaign exists and belongs to the authenticated user
    const existingCampaign = await Campaign.findOne({
      _id: req.params.id,
      userId: req.user._id,
    });
    if (!existingCampaign) {
      throw new ApiError(404, "Campaign not found");
    }

    // Load brand before locking the campaign so missing brand never leaves it processing
    const brand = await Brand.findOne({
      _id: existingCampaign.brandId,
      userId: req.user._id,
    });
    if (!brand) {
      throw new ApiError(404, "Brand not found");
    }

    // Atomic duplicate guard: only transition from draft/failed -> processing
    const campaign = await Campaign.findOneAndUpdate(
      {
        _id: req.params.id,
        userId: req.user._id,
        status: { $in: ["draft", "failed"] },
      },
      { $set: { status: "processing" } },
      { new: true }
    );

    if (!campaign) {
      throw new ApiError(409, "Generation already in progress or completed");
    }

    try {
      const aiData = await generatePostsForCampaign(brand, campaign);
      if (!Array.isArray(aiData?.posts)) {
        throw new ApiError(502, "AI service returned an invalid response.");
      }

      const postDocs = aiData.posts.map((post) => ({
        campaignId: campaign._id,
        brandId: brand._id,
        userId: req.user._id,
        platform: post.platform,
        content: post.content.trim(),
        hashtags: Array.isArray(post.hashtags)
          ? post.hashtags.map((tag) => String(tag).trim()).filter(Boolean)
          : [],
        cta: post.cta.trim(),
        status: "pending",
        regenerationCount: 0,
      }));

      const savedPosts = await GeneratedPost.insertMany(postDocs);

      const updatedCampaign = await Campaign.findOneAndUpdate(
        { _id: campaign._id, userId: req.user._id },
        {
          $set: {
            status: "completed",
            blogSummary: aiData.blogSummary || {},
          },
        },
        { new: true }
      ).populate("brandId", "brandName industry");

      res.status(200).json({
        success: true,
        message: "Posts generated successfully",
        data: {
          campaign: updatedCampaign,
          posts: savedPosts,
          avoidWordViolations: Array.isArray(aiData.avoidWordViolations)
            ? aiData.avoidWordViolations
            : [],
        },
      });
    } catch (genError) {
      // Never leave campaign stuck in processing; clean up any partial posts
      await GeneratedPost.deleteMany({
        campaignId: campaign._id,
        userId: req.user._id,
      });
      await Campaign.findOneAndUpdate(
        { _id: campaign._id, userId: req.user._id },
        { $set: { status: "failed" } }
      );
      if (genError.name === "ValidationError") {
        throw new ApiError(502, "AI service returned an invalid post format.");
      }
      throw genError;
    }
  } catch (error) {
    next(error);
  }
};

export const getCampaignPosts = async (req, res, next) => {
  try {
    const campaign = await Campaign.findOne({
      _id: req.params.id,
      userId: req.user._id,
    });
    if (!campaign) {
      throw new ApiError(404, "Campaign not found");
    }

    const posts = await GeneratedPost.find({
      campaignId: campaign._id,
      userId: req.user._id,
    }).sort({ createdAt: 1, _id: 1 });

    res.status(200).json({
      success: true,
      count: posts.length,
      data: { posts },
    });
  } catch (error) {
    next(error);
  }
};
