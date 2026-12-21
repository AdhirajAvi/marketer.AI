import { Brand } from "../models/Brand.js";
import { Campaign } from "../models/Campaign.js";
import { GeneratedPost } from "../models/GeneratedPost.js";
import {
  deleteBrandData,
  indexApprovedPost,
  regenerateSinglePost,
} from "../services/generationService.js";
import { ApiError } from "../utils/ApiError.js";

const MAX_REGENERATIONS = 3;
const ALLOWED_POST_UPDATE_FIELDS = ["content", "hashtags", "cta"];

// Whitelist editable fields so platform, status, userId, and counts cannot be mass-assigned
function pickAllowedPostFields(body) {
  const updates = {};
  for (const field of ALLOWED_POST_UPDATE_FIELDS) {
    if (body[field] !== undefined) {
      updates[field] = body[field];
    }
  }
  return updates;
}

export const getPostById = async (req, res, next) => {
  try {
    const post = await GeneratedPost.findOne({
      _id: req.params.id,
      userId: req.user._id,
    });

    if (!post) {
      throw new ApiError(404, "Post not found");
    }

    res.status(200).json({
      success: true,
      data: { post },
    });
  } catch (error) {
    next(error);
  }
};

export const updatePost = async (req, res, next) => {
  try {
    const updates = pickAllowedPostFields(req.body);

    if (Object.keys(updates).length === 0) {
      throw new ApiError(
        400,
        "Provide at least one editable field: content, hashtags, or cta"
      );
    }

    const post = await GeneratedPost.findOneAndUpdate(
      { _id: req.params.id, userId: req.user._id },
      { $set: updates },
      { new: true, runValidators: true }
    );

    if (!post) {
      throw new ApiError(404, "Post not found");
    }

    if (post.status === "approved") {
      try {
        await indexApprovedPost(post);
      } catch (ragError) {
        console.warn(
          "RAG index failed on approved post edit:",
          ragError.statusCode || ragError.name
        );
      }
    }

    res.status(200).json({
      success: true,
      message: "Post updated successfully",
      data: { post },
    });
  } catch (error) {
    next(error);
  }
};

export const updatePostStatus = async (req, res, next) => {
  try {
    const existingPost = await GeneratedPost.findOne({
      _id: req.params.id,
      userId: req.user._id,
    });

    if (!existingPost) {
      throw new ApiError(404, "Post not found");
    }

    const post = await GeneratedPost.findOneAndUpdate(
      { _id: req.params.id, userId: req.user._id },
      { $set: { status: req.body.status } },
      { new: true, runValidators: true }
    );

    if (!post) {
      throw new ApiError(404, "Post not found");
    }

    if (post.status === "approved") {
      try {
        await indexApprovedPost(post);
      } catch (ragError) {
        console.warn(
          "RAG index failed on post approve:",
          ragError.statusCode || ragError.name
        );
      }
    } else if (existingPost.status === "approved") {
      try {
        await deleteBrandData(post.brandId, { postId: String(post._id) });
      } catch (ragError) {
        console.warn(
          "RAG delete failed on post status change:",
          ragError.statusCode || ragError.name
        );
      }
    }

    res.status(200).json({
      success: true,
      message: "Post status updated successfully",
      data: { post },
    });
  } catch (error) {
    next(error);
  }
};

export const regeneratePost = async (req, res, next) => {
  try {
    const existingPost = await GeneratedPost.findOne({
      _id: req.params.id,
      userId: req.user._id,
    });
    if (!existingPost) {
      throw new ApiError(404, "Post not found");
    }

    if (existingPost.regenerationCount >= MAX_REGENERATIONS) {
      throw new ApiError(
        429,
        `Maximum regeneration limit (${MAX_REGENERATIONS}) reached for this post`
      );
    }

    if (existingPost.isRegenerating) {
      throw new ApiError(409, "Post regeneration is already in progress");
    }

    const [brand, campaign] = await Promise.all([
      Brand.findOne({ _id: existingPost.brandId, userId: req.user._id }),
      Campaign.findOne({ _id: existingPost.campaignId, userId: req.user._id }),
    ]);

    if (!brand || !campaign) {
      throw new ApiError(404, "Associated brand or campaign not found");
    }

    // Atomically claim the regeneration slot and increment count to prevent race conditions
    const lockedPost = await GeneratedPost.findOneAndUpdate(
      {
        _id: req.params.id,
        userId: req.user._id,
        regenerationCount: { $lt: MAX_REGENERATIONS },
        isRegenerating: { $ne: true },
      },
      {
        $inc: { regenerationCount: 1 },
        $set: { isRegenerating: true },
      },
      { new: true }
    );

    if (!lockedPost) {
      const latest = await GeneratedPost.findOne({
        _id: req.params.id,
        userId: req.user._id,
      });
      if (latest && latest.regenerationCount >= MAX_REGENERATIONS) {
        throw new ApiError(
          429,
          `Maximum regeneration limit (${MAX_REGENERATIONS}) reached for this post`
        );
      }
      throw new ApiError(409, "Post regeneration is already in progress");
    }

    try {
      const wasApproved = lockedPost.status === "approved";
      const aiData = await regenerateSinglePost(
        brand,
        campaign,
        lockedPost,
        req.body?.instruction
      );

      const regenerated = aiData.post;

      const updatedPost = await GeneratedPost.findOneAndUpdate(
        { _id: lockedPost._id, userId: req.user._id },
        {
          $set: {
            content: regenerated.content.trim(),
            hashtags: Array.isArray(regenerated.hashtags)
              ? regenerated.hashtags.map((tag) => String(tag).trim()).filter(Boolean)
              : [],
            cta: regenerated.cta.trim(),
            status: "pending",
            isRegenerating: false,
          },
        },
        { new: true, runValidators: true }
      );

      if (wasApproved && updatedPost) {
        try {
          await deleteBrandData(updatedPost.brandId, {
            postId: String(updatedPost._id),
          });
        } catch (ragError) {
          console.warn(
            "RAG delete failed on approved post regenerate:",
            ragError.statusCode || ragError.name
          );
        }
      }

      res.status(200).json({
        success: true,
        message: "Post regenerated successfully",
        data: {
          post: updatedPost,
          avoidWordViolations: Array.isArray(aiData.avoidWordViolations)
            ? aiData.avoidWordViolations
            : [],
        },
      });
    } catch (regenError) {
      // Roll back the atomic increment and lock if AI generation failed
      await GeneratedPost.findOneAndUpdate(
        { _id: lockedPost._id, userId: req.user._id },
        {
          $inc: { regenerationCount: -1 },
          $set: { isRegenerating: false },
        }
      );
      throw regenError;
    }
  } catch (error) {
    next(error);
  }
};
