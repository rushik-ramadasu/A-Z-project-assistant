import { useEffect, useState, type MouseEvent } from "react";
import { flushSync } from "react-dom";

export type ThemeMode = "dark" | "light";

type ViewTransitionLike = {
  ready: Promise<void>;
  finished: Promise<void>;
};

type DocumentWithVT = Document & {
  startViewTransition?: (cb: () => void) => ViewTransitionLike;
};

export function useTheme() {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const attr = document.documentElement.getAttribute("data-theme");
    return attr === "dark" ? "dark" : "light";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("az_theme_v2", theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const toggleTheme = (event?: MouseEvent<HTMLElement>) => {
    const nextTheme: ThemeMode = theme === "dark" ? "light" : "dark";
    const doc = document as DocumentWithVT;
    const prefersReduced =
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (!doc.startViewTransition || prefersReduced) {
      setTheme(nextTheme);
      return;
    }

    let x = window.innerWidth - 40;
    let y = 32;
    if (event?.currentTarget) {
      const rect = event.currentTarget.getBoundingClientRect();
      x = rect.left + rect.width / 2;
      y = rect.top + rect.height / 2;
    } else if (event) {
      x = event.clientX;
      y = event.clientY;
    }

    const endRadius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y)
    );

    const root = document.documentElement;
    root.setAttribute("data-theme-transitioning", "true");

    const transition = doc.startViewTransition(() => {
      flushSync(() => {
        root.setAttribute("data-theme", nextTheme);
        setTheme(nextTheme);
      });
    });

    transition.ready
      .then(() => {
        root.animate(
          {
            clipPath: [
              `circle(0px at ${x}px ${y}px)`,
              `circle(${endRadius}px at ${x}px ${y}px)`,
            ],
          },
          {
            duration: 550,
            easing: "cubic-bezier(0.22, 1, 0.36, 1)",
            pseudoElement: "::view-transition-new(root)",
          }
        );
      })
      .catch(() => {
        // ignore aborted transition
      });

    transition.finished.finally(() => {
      root.removeAttribute("data-theme-transitioning");
    });
  };

  return { theme, toggleTheme };
}
