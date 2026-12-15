import mongoose from "mongoose";

export const CAMPAIGN_STATUSES = ["draft", "processing", "completed", "failed"];

const campaignSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
    },
    brandId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "Brand",
      required: true,
    },
    title: {
      type: String,
      required: [true, "Campaign title is required"],
      trim: true,
      maxlength: [200, "Title cannot exceed 200 characters"],
    },
    blogContent: {
      type: String,
      required: [true, "Blog content is required"],
      trim: true,
    },
    blogSummary: {
      type: mongoose.Schema.Types.Mixed,
      default: {},
    },
    status: {
      type: String,
      enum: {
        values: CAMPAIGN_STATUSES,
        message: "Status must be draft, processing, completed, or failed",
      },
      default: "draft",
    },
  },
  {
    timestamps: true,
  }
);

// Fast lookup of a user's campaigns sorted by newest first
campaignSchema.index({ userId: 1, createdAt: -1 });

export const Campaign = mongoose.model("Campaign", campaignSchema);
