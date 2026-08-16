import { fetchUser, fetchPosts } from "./api";

export interface Dashboard {
  name: string;
  active: boolean;
  posts: { id: string; title: string }[];
}

export function buildDashboard(userId: string): Dashboard {
  const user = fetchUser(userId);
  const posts = fetchPosts(userId).map(({ id, title }) => ({ id, title }));

  return {
    name: user.name,
    active: user.status === "active",
    posts,
  };
}
