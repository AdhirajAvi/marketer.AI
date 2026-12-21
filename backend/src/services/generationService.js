import { deleteFromAiService, postToAiService } from "../utils/aiClient.js";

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
    brandId: String(brand._id),
    brand: mapBrandToAiPayload(brand),
    blog: {
      title: campaign.title,
      content: campaign.blogContent,
    },
  });
}

export function regenerateSinglePost(brand, campaign, post, instruction) {
  return postToAiService("/regenerate-post", {
    brandId: String(brand._id),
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

export function ingestBrandData(brand) {
  const previousPosts = Array.isArray(brand.previousPosts)
    ? brand.previousPosts.map(({ platform, content }) => ({
        platform,
        content,
      }))
    : [];

  return postToAiService("/ingest-brand-data", {
    brandId: String(brand._id),
    guidelines: brand.guidelines || null,
    previousPosts,
  });
}

export function indexApprovedPost(post) {
  return postToAiService("/index-approved-post", {
    brandId: String(post.brandId),
    campaignId: String(post.campaignId),
    postId: String(post._id),
    platform: post.platform,
    content: post.content,
  });
}

export function deleteBrandData(brandId, params = {}) {
  const encodedBrandId = encodeURIComponent(String(brandId));
  return deleteFromAiService(`/brand-data/${encodedBrandId}`, params);
}
