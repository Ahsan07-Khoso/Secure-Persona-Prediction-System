import type { UserRef } from "../../types/models";

export function UserCell({ user }: { user: UserRef | null }) {
  return user ? <span className="font-medium">{user.username}</span> : <span className="text-ink-muted">Anonymous</span>;
}
