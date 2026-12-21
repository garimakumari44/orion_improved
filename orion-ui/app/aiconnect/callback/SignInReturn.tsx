"use client";
import { useEffect, useRef } from "react";
import { finishSignIn } from "@tensorpass/aiconnect/callback";
export default function SignInReturn() {
  const ran = useRef(false);
  useEffect(() => { if (!ran.current) { ran.current = true; finishSignIn(); } }, []);
  return <main className="p-6">Completing AI Connect sign-in…</main>;
}
