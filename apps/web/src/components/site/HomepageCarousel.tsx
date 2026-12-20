import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { getApiBaseUrl, isApiConfigured, publicApiRequest } from "@/lib/api";

type HomepageSlide = {
  id: number;
  title: string;
  summary?: string;
  body?: string;
  image_url?: string | null;
  link_label?: string;
  link_url?: string;
  sort_order?: number;
};

function safeDestination(value?: string) {
  if (!value) return "";
  if (value.startsWith("/") && !value.startsWith("//")) return value;
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.toString() : "";
  } catch {
    return "";
  }
}

function mediaUrl(value?: string | null) {
  if (!value) return "";
  return value.startsWith("/api/v1/") && getApiBaseUrl()
    ? getApiBaseUrl() + value
    : value;
}

export function HomepageCarousel() {
  const slidesQuery = useQuery({
    queryKey: ["public-homepage-carousel"],
    queryFn: () => publicApiRequest<HomepageSlide[]>("/public-site/homepage-carousel"),
    enabled: isApiConfigured(),
    retry: 1,
    staleTime: 30_000,
  });
  const slides = [...(slidesQuery.data ?? [])].sort(
    (a, b) => (a.sort_order ?? 100) - (b.sort_order ?? 100),
  );
  const [activeIndex, setActiveIndex] = useState(0);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    setActiveIndex((index) => Math.min(index, Math.max(0, slides.length - 1)));
  }, [slides.length]);

  useEffect(() => {
    if (slides.length < 2 || paused) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => {
      setActiveIndex((index) => (index + 1) % slides.length);
    }, 6000);
    return () => window.clearInterval(timer);
  }, [slides.length, paused]);

  if (!slides.length) return null;
  const slide = slides[activeIndex];
  const destination = safeDestination(slide.link_url);
  const image = mediaUrl(slide.image_url);

  return (
    <section
      aria-label="Featured OneCore updates"
      aria-roledescription="carousel"
      className="container-page py-8 md:py-12"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setPaused(false);
      }}
    >
      <div className="relative isolate min-h-[22rem] overflow-hidden rounded-2xl border bg-slate-950 text-white shadow-elevated md:min-h-[28rem]">
        {image ? (
          <img
            src={image}
            alt=""
            aria-hidden="true"
            className="absolute inset-0 h-full w-full object-cover opacity-45"
            loading={activeIndex === 0 ? "eager" : "lazy"}
          />
        ) : null}
        <div className="absolute inset-0 bg-gradient-to-r from-slate-950/95 via-slate-950/75 to-slate-950/25" />
        <div className="relative z-10 flex min-h-[22rem] flex-col justify-center px-6 py-12 md:min-h-[28rem] md:max-w-3xl md:px-14">
          <p className="eyebrow text-primary-foreground/80">OneCore highlights</p>
          <h2 className="mt-4 text-3xl font-semibold leading-tight md:text-5xl">{slide.title}</h2>
          {slide.summary ? <p className="mt-4 max-w-2xl text-base text-white/85 md:text-lg">{slide.summary}</p> : null}
          {slide.body ? <p className="mt-3 max-w-2xl whitespace-pre-wrap text-sm leading-6 text-white/75">{slide.body}</p> : null}
          {destination ? (
            <a
              href={destination}
              target={destination.startsWith("https://") ? "_blank" : undefined}
              rel={destination.startsWith("https://") ? "noreferrer" : undefined}
              className="mt-7 inline-flex w-fit items-center rounded-md bg-white px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-white/90 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"
            >
              {slide.link_label || "Discover more"}
            </a>
          ) : null}
        </div>
        {slides.length > 1 ? (
          <>
            <button
              type="button"
              aria-label="Previous slide"
              onClick={() => setActiveIndex((index) => (index - 1 + slides.length) % slides.length)}
              className="absolute left-3 top-1/2 z-20 grid size-10 -translate-y-1/2 place-items-center rounded-full border border-white/30 bg-black/35 text-white hover:bg-black/60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white md:left-5"
            >
              <ChevronLeft className="size-5" />
            </button>
            <button
              type="button"
              aria-label="Next slide"
              onClick={() => setActiveIndex((index) => (index + 1) % slides.length)}
              className="absolute right-3 top-1/2 z-20 grid size-10 -translate-y-1/2 place-items-center rounded-full border border-white/30 bg-black/35 text-white hover:bg-black/60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-white md:right-5"
            >
              <ChevronRight className="size-5" />
            </button>
            <div className="absolute bottom-4 left-1/2 z-20 flex -translate-x-1/2 items-center gap-2" aria-label="Choose slide">
              {slides.map((item, index) => (
                <button
                  key={item.id}
                  type="button"
                  aria-label={`Go to slide ${index + 1}`}
                  aria-current={index === activeIndex ? "true" : undefined}
                  onClick={() => setActiveIndex(index)}
                  className={`h-2.5 rounded-full transition-all focus-visible:outline focus-visible:outline-2 focus-visible:outline-white ${index === activeIndex ? "w-8 bg-white" : "w-2.5 bg-white/50 hover:bg-white/80"}`}
                />
              ))}
            </div>
          </>
        ) : null}
      </div>
      <p className="sr-only" aria-live="polite">Slide {activeIndex + 1} of {slides.length}: {slide.title}</p>
    </section>
  );
}
