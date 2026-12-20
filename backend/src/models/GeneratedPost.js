import mongoose from "mongoose";
import { PLATFORMS } from "./Brand.js";

export const POST_STATUSES = ["pending", "approved", "rejected"];

const generatedPostSchema = new mongoose.Schema(
  {
    campaignId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "Campaign",
      required: true,
      index: true,
    },
    brandId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "Brand",
      required: true,
      index: true,
    },
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
      index: true,
    },
    platform: {
      type: String,
      enum: {
        values: PLATFORMS,
        message: "Platform must be LinkedIn, Instagram, X, or Facebook",
      },
      required: [true, "Platform is required"],
    },
    content: {
      type: String,
      required: [true, "Post content is required"],
      trim: true,
    },
    hashtags: {
      type: [String],
      default: [],
    },
    cta: {
      type: String,
      required: [true, "CTA is required"],
      trim: true,
    },
    status: {
      type: String,
      enum: {
        values: POST_STATUSES,
        message: "Status must be pending, approved, or rejected",
      },
      default: "pending",
    },
    regenerationCount: {
      type: Number,
      default: 0,
      min: 0,
    },
    isRegenerating: {
      type: Boolean,
      default: false,
    },
    evaluation: {
      type: mongoose.Schema.Types.Mixed,
      default: {},
    },
  },
  {
    timestamps: true,
  }
);

generatedPostSchema.index({ campaignId: 1, platform: 1 });

export const GeneratedPost = mongoose.model(
  "GeneratedPost",
  generatedPostSchema
);
