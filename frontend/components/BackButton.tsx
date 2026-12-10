"use client";

import { useRouter } from "next/navigation";

interface BackButtonProps {
  label?: string;
  onClick?: () => void;
  href?: string;
}

export function BackButton({ label = "Back", onClick, href }: BackButtonProps) {
  const router = useRouter();

  const handleClick = () => {
    if (onClick) {
      onClick();
    } else if (href) {
      router.push(href);
    } else {
      router.back();
    }
  };

  return (
    <button
      onClick={handleClick}
      className="group flex items-center gap-2 text-sm text-muted hover:text-navy transition-colors mb-4"
    >
      <span className="flex items-center justify-center w-7 h-7 rounded-full bg-panel group-hover:bg-navy group-hover:text-white transition-all">
        <svg
          className="w-4 h-4 transform group-hover:-translate-x-0.5 transition-transform"
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M15 19l-7-7 7-7"
          />
        </svg>
      </span>
      <span className="group-hover:underline">{label}</span>
    </button>
  );
}
