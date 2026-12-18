import { useState } from "react";
import PostCard from "./PostCard";

const TABS = ["All", "LinkedIn", "Instagram", "X", "Facebook"];

export default function PostTabs({ posts, onPostUpdated }) {
  const [activeTab, setActiveTab] = useState("All");

  const counts = {
    All: posts.length,
    LinkedIn: 0,
    Instagram: 0,
    X: 0,
    Facebook: 0,
  };

  for (const post of posts) {
    if (counts[post.platform] !== undefined) {
      counts[post.platform] += 1;
    }
  }

  const visiblePosts =
    activeTab === "All"
      ? posts
      : posts.filter((post) => post.platform === activeTab);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {TABS.map((tab) => {
          const isActive = activeTab === tab;
          return (
            <button
              key={tab}
              type="button"
              onClick={() => setActiveTab(tab)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium cursor-pointer transition-colors ${
                isActive
                  ? "bg-slate-900 text-white"
                  : "bg-white border border-slate-200 text-slate-700 hover:bg-slate-100"
              }`}
            >
              {tab} ({counts[tab]})
            </button>
          );
        })}
      </div>

      {visiblePosts.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-lg p-6 text-center text-sm text-slate-500">
          No posts for {activeTab}.
        </div>
      ) : (
        <div className="space-y-4">
          {visiblePosts.map((post) => (
            <PostCard key={post._id} post={post} onPostUpdated={onPostUpdated} />
          ))}
        </div>
      )}
    </div>
  );
}
