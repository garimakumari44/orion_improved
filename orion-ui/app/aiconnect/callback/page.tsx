import type { Metadata } from "next";
import SignInReturn from "./SignInReturn";

export const metadata: Metadata = { title: "AI Connect sign-in", robots: { index: false, follow: false } };
export default function CallbackPage() {
  return <SignInReturn />;
}
