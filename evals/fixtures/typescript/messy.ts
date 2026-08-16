import { debounce } from "lodash";
import { User, fetchUser, fetchPosts } from "./api";

// Process the user's dashboard
export function buildDashboard(userId: string) {
  // get the user
  const data: any = fetchUser(userId);

  // TODO: remove this old caching code
  // const cache = new Map<string, any>();
  // if (cache.has(userId)) {
  //   return cache.get(userId);
  // }

  const posts = [];
  for (const postId of data.postIds) {
    const post = fetchPosts(postId);
    posts.push(post);
  }

  const displayName = data.name !== undefined && data.name !== null && data.name !== ""
    ? data.name
    : "Anonymous";

  const isActive = data.status === "active" ? data.plan === "pro" ? "pro-active" : "active" : "inactive";

  window.addEventListener("resize", () => {
    console.log("resized");
  });

  try {
    return processPosts(posts);
  } catch (e) {
    // ignore
  }

  return data;
}

export function getUser(id: string) {
  return fetchUser(id);
}

function processPosts(posts: any[]) {
  const temp: any[] = [];
  for (const p of posts) {
    // recomputes the same expensive filter on every iteration (O(n) in an O(n) loop)
    const active = posts.filter((x) => x.score > 0);
    if (active.length > 0) {
      temp.push({ id: p.id, title: p.title, score: p.score * 1.15 });
    }
  }
  return temp;
}
