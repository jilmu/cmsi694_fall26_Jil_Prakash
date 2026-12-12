"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  BadgeCheck,
  BookOpen,
  Briefcase,
  ClipboardList,
  Library,
  Link2,
  MessageSquare,
  Search,
  ShieldCheck,
} from "lucide-react";

const PATHS = [
  {
    icon: BookOpen,
    visa: "F-1",
    label: "Study in the U.S.",
    description: "Admitted to a U.S. school? See the F-1 student visa requirements, documents and steps.",
    query: "I've been admitted to a U.S. university and want to study there.",
  },
  {
    icon: Briefcase,
    visa: "H-1B",
    label: "Work in the U.S.",
    description: "Have a job offer from a U.S. employer? See how the H-1B specialty occupation visa works.",
    query: "I have a job offer from a U.S. employer.",
  },
];

const STEPS = [
  { icon: MessageSquare, title: "Describe your situation", text: "In your own words, or with a short form." },
  { icon: BadgeCheck, title: "Get matched", text: "Clear rules pick F-1 or H-1B, or suggest other visas that could fit." },
  { icon: Link2, title: "See a cited checklist", text: "Every requirement links to the official .gov page." },
  { icon: ShieldCheck, title: "Ask follow-ups", text: "Answers come only from those sources and are fact-checked." },
];

export default function HomePage() {
  const router = useRouter();
  const [query, setQuery] = useState("");

  const ask = (text: string) => router.push(`/chat?q=${encodeURIComponent(text.trim())}`);

  return (
    <div className="flex flex-col">
      <section className="relative bg-gradient-to-br from-brand-900 via-brand-800 to-brand-700 text-white">
        <div className="relative max-w-4xl mx-auto px-4 py-16 sm:py-24 text-center">
          <div className="inline-flex items-center gap-2 bg-white/10 border border-white/20 rounded-full px-4 py-1.5 text-sm mb-6">
            <span className="w-2 h-2 bg-accent-500 rounded-full" />
            <span>F-1, H-1B and 30+ other U.S. visas · official U.S. sources</span>
          </div>

          <h1 className="text-4xl sm:text-6xl font-bold mb-6 leading-tight">
            Find your U.S. visa path,
            <span className="text-brand-200"> with sources</span>
          </h1>

          <p className="text-lg sm:text-xl text-brand-100 mb-10 max-w-2xl mx-auto">
            Tell VisaPath what you want to do in the United States. It matches you to the right visa and shows
            what you need, with every item linked to the official government page it comes from.
          </p>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (query.trim()) ask(query);
            }}
            className="max-w-2xl mx-auto"
          >
            <div className="flex flex-col sm:flex-row gap-2 bg-white rounded-2xl p-2 shadow-2xl">
              <label className="flex-1 flex items-center gap-3 pl-3">
                <Search className="w-5 h-5 text-slate-400 flex-shrink-0" />
                <span className="sr-only">Describe your situation</span>
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="e.g. I'm from India and got into a master's program in Texas"
                  className="flex-1 min-w-0 bg-transparent text-slate-900 placeholder:text-slate-400 outline-none text-base py-2"
                />
              </label>
              <button type="submit" className="btn-primary rounded-xl px-6 py-3 text-base justify-center" disabled={!query.trim()}>
                Ask the assistant
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </form>

          <p className="text-brand-200 text-sm mt-4">
            Prefer a form?{" "}
            <Link href="/intake" className="underline underline-offset-2 hover:text-white">
              Answer a few quick questions instead
            </Link>
          </p>
        </div>
      </section>

      <section className="max-w-5xl mx-auto px-4 py-14 w-full">
        <h2 className="text-2xl sm:text-3xl font-bold text-slate-900 mb-8 text-center">What are you planning?</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {PATHS.map((p) => (
            <button
              key={p.visa}
              onClick={() => ask(p.query)}
              className="text-left rounded-2xl border-2 border-slate-200 bg-white p-6 transition-all hover:border-brand-300 hover:shadow-md"
            >
              <div className="flex items-center gap-3 mb-3">
                <div className="w-10 h-10 rounded-lg bg-brand-50 flex items-center justify-center">
                  <p.icon className="w-5 h-5 text-brand-600" />
                </div>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">{p.visa}</span>
              </div>
              <h3 className="font-semibold text-slate-900 mb-1">{p.label}</h3>
              <p className="text-sm text-slate-600">{p.description}</p>
              <div className="flex items-center gap-1 mt-4 text-sm font-medium text-brand-600">
                Start <ArrowRight className="w-3.5 h-3.5" />
              </div>
            </button>
          ))}
          <Link
            href="/visas"
            className="text-left rounded-2xl border-2 border-slate-200 bg-white p-6 transition-all hover:border-brand-300 hover:shadow-md"
          >
            <div className="flex items-center gap-3 mb-3">
              <div className="w-10 h-10 rounded-lg bg-brand-50 flex items-center justify-center">
                <Library className="w-5 h-5 text-brand-600" />
              </div>
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">35 visas</span>
            </div>
            <h3 className="font-semibold text-slate-900 mb-1">Something else</h3>
            <p className="text-sm text-slate-600">Family, exchange, investors, visiting, green cards: browse every common U.S. visa.</p>
            <div className="flex items-center gap-1 mt-4 text-sm font-medium text-brand-600">
              Browse all visas <ArrowRight className="w-3.5 h-3.5" />
            </div>
          </Link>
        </div>
      </section>

      <section className="bg-white border-y border-slate-200">
        <div className="max-w-5xl mx-auto px-4 py-14">
          <h2 className="text-2xl font-bold text-slate-900 mb-8 text-center">How it works</h2>
          <ol className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
            {STEPS.map((s, i) => (
              <li key={s.title} className="flex gap-3">
                <span className="flex-none w-8 h-8 rounded-full bg-brand-600 text-white text-sm font-semibold flex items-center justify-center">
                  {i + 1}
                </span>
                <div>
                  <h3 className="font-semibold text-slate-900 flex items-center gap-1.5">
                    <s.icon className="w-4 h-4 text-brand-600" /> {s.title}
                  </h3>
                  <p className="text-sm text-slate-600 mt-1">{s.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="max-w-5xl mx-auto px-4 py-14 text-center">
        <p className="text-slate-600 max-w-2xl mx-auto">
          VisaPath has full checklists for the F-1 and H-1B, an overview of{" "}
          <Link href="/visas" className="font-medium text-brand-600 hover:text-brand-700">every common U.S. visa</Link>, and is not legal advice.{" "}
          <Link href="/about" className="font-medium text-brand-600 hover:text-brand-700">
            Read about our sources and limits
          </Link>
          .
        </p>
        <div className="mt-6 flex items-center justify-center gap-3 flex-wrap">
          <Link href="/chat" className="btn-primary px-6 py-3">
            <MessageSquare className="w-4 h-4" /> Chat with the assistant
          </Link>
          <Link href="/intake" className="btn-secondary px-6 py-3">
            <ClipboardList className="w-4 h-4" /> Use the form
          </Link>
        </div>
      </section>
    </div>
  );
}
