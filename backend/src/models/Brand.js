import mongoose from "mongoose";

export const PLATFORMS = ["LinkedIn", "Instagram", "X", "Facebook"];

const previousPostSchema = new mongoose.Schema(
  {
    platform: {
      type: String,
      enum: {
        values: PLATFORMS,
        message: "Platform must be LinkedIn, Instagram, X, or Facebook",
      },
      required: [true, "Previous post platform is required"],
    },
    content: {
      type: String,
      required: [true, "Previous post content is required"],
      trim: true,
    },
  },
  { _id: false }
);

const brandSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
      index: true,
    },
    brandName: {
      type: String,
      required: [true, "Brand name is required"],
      trim: true,
      maxlength: [120, "Brand name cannot exceed 120 characters"],
    },
    description: {
      type: String,
      required: [true, "Brand description is required"],
      trim: true,
      maxlength: [2000, "Description cannot exceed 2000 characters"],
    },
    industry: {
      type: String,
      required: [true, "Industry is required"],
      trim: true,
      maxlength: [120, "Industry cannot exceed 120 characters"],
    },
    targetAudience: {
      type: String,
      required: [true, "Target audience is required"],
      trim: true,
      maxlength: [500, "Target audience cannot exceed 500 characters"],
    },
    tone: {
      type: [String],
      required: [true, "At least one tone is required"],
      validate: {
        validator: (arr) => Array.isArray(arr) && arr.length > 0,
        message: "At least one tone is required",
      },
    },
    writingStyle: {
      type: String,
      required: [true, "Writing style is required"],
      trim: true,
      maxlength: [500, "Writing style cannot exceed 500 characters"],
    },
    preferredCTA: {
      type: [String],
      required: [true, "At least one preferred CTA is required"],
      validate: {
        validator: (arr) => Array.isArray(arr) && arr.length > 0,
        message: "At least one preferred CTA is required",
      },
    },
    avoidWords: {
      type: [String],
      default: [],
    },
    guidelines: {
      type: String,
      default: "",
      trim: true,
    },
    previousPosts: {
      type: [previousPostSchema],
      default: [],
    },
  },
  {
    timestamps: true,
  }
);

// Prevent the same user from creating two brands with the exact same name
brandSchema.index({ userId: 1, brandName: 1 }, { unique: true });

export const Brand = mongoose.model("Brand", brandSchema);
