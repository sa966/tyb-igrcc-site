"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";

const SECTIONS = [
  { id: "overview", label: "Overview" },
  { id: "contact-channels", label: "Contact Channels" },
  { id: "hours", label: "Support Hours" },
  { id: "help-topics", label: "Common Requests" },
  { id: "before-contacting", label: "Before You Contact Us" },
  { id: "response-times", label: "Response Times" },
  { id: "escalation", label: "Escalation" },
  { id: "contact", label: "Contact Us" },
];

export function SupportClient({ children }: { children: React.ReactNode }) {
  const [activeSection, setActiveSection] = useState(SECTIONS[0].id);
  const [isScrolling, setIsScrolling] = useState(false);

  useEffect(() => {
    const handleScroll = () => {
      if (isScrolling) return;

      const sections = SECTIONS.map((section) => {
        const element = document.getElementById(section.id);
        if (!element) return null;
        const rect = element.getBoundingClientRect();
        return {
          id: section.id,
          top: rect.top,
          bottom: rect.bottom,
        };
      }).filter(Boolean) as Array<{ id: string; top: number; bottom: number }>;

      const scrollPosition = window.scrollY + 200;

      for (const section of sections) {
        if (scrollPosition >= section.top && scrollPosition < section.bottom) {
          setActiveSection(section.id);
          break;
        }
      }
    };

    window.addEventListener("scroll", handleScroll);
    handleScroll();

    return () => window.removeEventListener("scroll", handleScroll);
  }, [isScrolling]);

  const scrollToSection = (sectionId: string) => {
    setIsScrolling(true);
    const element = document.getElementById(sectionId);
    if (element) {
      const offset = 100;
      const elementPosition = element.getBoundingClientRect().top;
      const offsetPosition = elementPosition + window.scrollY - offset;

      window.scrollTo({
        top: offsetPosition,
        behavior: "smooth",
      });

      setActiveSection(sectionId);
    }
    setTimeout(() => setIsScrolling(false), 1000);
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-muted to-white">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="mb-8">
          <Link
            href="/"
            className="inline-flex items-center text-sm font-medium text-primary/70 transition hover:text-foreground"
          >
            ← Back to Home
          </Link>
        </div>

        <header className="mb-12">
          <h1 className="mb-4 text-4xl font-bold text-foreground">Support</h1>
          <p className="text-sm text-primary/70">
            Last updated:{" "}
            {new Date().toLocaleDateString("en-US", {
              year: "numeric",
              month: "long",
              day: "numeric",
            })}
          </p>
        </header>

        <div className="flex gap-8">
          <aside className="hidden w-64 flex-shrink-0 lg:block">
            <div className="sticky top-24">
              <nav className="rounded-lg border border-border bg-card p-4">
                <h3 className="mb-4 px-2 text-sm font-semibold text-foreground">Contents</h3>
                <ul className="space-y-1">
                  {SECTIONS.map((section) => (
                    <li key={section.id}>
                      <button
                        onClick={() => scrollToSection(section.id)}
                        className={cn(
                          "w-full rounded-lg px-3 py-2 text-left text-sm font-medium transition-all duration-200",
                          "hover:bg-muted hover:text-foreground",
                          activeSection === section.id
                            ? "border-l-4 border-primary bg-muted text-foreground"
                            : "text-primary/70"
                        )}
                      >
                        {section.label}
                      </button>
                    </li>
                  ))}
                </ul>
              </nav>
            </div>
          </aside>

          <div className="min-w-0 flex-1">{children}</div>
        </div>

        <div className="mt-12 space-x-6 border-t border-accent pt-8 text-center">
          <Link
            href="/privacy"
            className="text-sm font-medium text-primary/70 transition hover:text-foreground"
          >
            View Privacy Policy
          </Link>
          <span className="text-primary/40">•</span>
          <Link
            href="/terms"
            className="text-sm font-medium text-primary/70 transition hover:text-foreground"
          >
            View Terms and Conditions
          </Link>
          <span className="text-primary/40">•</span>
          <Link
            href="/delete-account"
            className="text-sm font-medium text-primary/70 transition hover:text-foreground"
          >
            Delete Account Help
          </Link>
        </div>
      </div>
    </div>
  );
}
