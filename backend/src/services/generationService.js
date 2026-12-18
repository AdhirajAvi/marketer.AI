import { postToAiService } from "../utils/aiClient.js";

export function mapBrandToAiPayload(brand) {
  return {
    brandName: brand.brandName,
    description: brand.description,
    industry: brand.industry,
    targetAudience: brand.targetAudience,
    tone: brand.tone,
    writingStyle: brand.writingStyle,
    preferredCTA: brand.preferredCTA,
    avoidWords: brand.avoidWords || [],
    guidelines: brand.guidelines || null,
  };
}

export function generatePostsForCampaign(brand, campaign) {
  return postToAiService("/generate-content", {
    brand: mapBrandToAiPayload(brand),
    blog: {
      title: campaign.title,
      content: campaign.blogContent,
    },
  });
}

export function regenerateSinglePost(brand, campaign, post, instruction) {
  return postToAiService("/regenerate-post", {
    brand: mapBrandToAiPayload(brand),
    blog: {
      title: campaign.title,
      content: campaign.blogContent,
    },
    platform: post.platform,
    currentPost: {
      platform: post.platform,
      content: post.content,
      hashtags: post.hashtags,
      cta: post.cta,
    },
    instruction: instruction || null,
  });
}
