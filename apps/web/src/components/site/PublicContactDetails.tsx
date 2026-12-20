import { useQuery } from "@tanstack/react-query";
import { Mail, MapPin, Phone, MessageCircle, Facebook, Music2, Twitter, Globe, Map } from "lucide-react";
import { describeApiError, isApiConfigured, publicApiRequest } from "@/lib/api";

type Office = { name: string; address: string; city: string; country: string };
type Profile = {
  phone: string; alternate_phone?: string; whatsapp?: string; email: string | null;
  whatsapp_url?: string | null; facebook_url?: string | null; x_url?: string | null;
  tiktok_url?: string | null; website_url?: string | null; map_url?: string | null;
  offices: Office[];
};
export function PublicContactDetails({ compact = false }: { compact?: boolean }) {
  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["onecore-public-contact"],
    queryFn: () => publicApiRequest<Profile>("/public-site/profile"),
    enabled: configured, retry: false, staleTime: 0, refetchInterval: 3000, refetchOnWindowFocus: true,
  });
  if (!configured) return compact ? null : <p className="text-sm text-muted-foreground">Configure the OneCore API to load current contact details.</p>;
  if (query.isLoading) return <p className="text-sm text-muted-foreground">Loading contact details…</p>;
  if (query.error) return <p role="alert" className="text-sm text-destructive">Contact details are unavailable: {describeApiError(query.error)}</p>;
  const profile = query.data ?? { phone: "", email: null, offices: [] };
  const phones = [profile.phone, profile.alternate_phone].filter(Boolean);
  const socials = [
    { label: "WhatsApp", href: profile.whatsapp_url || (profile.whatsapp ? "https://wa.me/" + profile.whatsapp.replace(/\\D/g, "") : ""), Icon: MessageCircle },
    { label: "Facebook", href: profile.facebook_url || "", Icon: Facebook },
    { label: "X", href: profile.x_url || "", Icon: Twitter },
    { label: "TikTok", href: profile.tiktok_url || "", Icon: Music2 },
    { label: "Website", href: profile.website_url || "", Icon: Globe },
  ].filter(item => item.href);
  const hasDetails = phones.length || profile.email || profile.offices.length || socials.length || profile.map_url;
  if (!hasDetails) return compact ? null : <p className="text-sm text-muted-foreground">OneCore public contact details have not been configured yet.</p>;
  return (
    <div className={compact ? "space-y-3" : "space-y-4"}>
      {(phones.length > 0 || profile.email) && <div className="space-y-2">
        {phones.map((phone, index) => <a key={phone} href={`tel:${phone.replace(/[^\\d+]/g, "")}`} className="flex items-center gap-2 text-sm text-ink-foreground/80 hover:text-ink-foreground"><Phone className="size-4 shrink-0" aria-hidden="true" />{phone}{index === 1 ? " (alternative)" : ""}</a>)}
        {profile.email && <a href={`mailto:${profile.email}`} className="flex items-center gap-2 break-all text-sm text-ink-foreground/80 hover:text-ink-foreground"><Mail className="size-4 shrink-0" aria-hidden="true" />{profile.email}</a>}
      </div>}
      {!!profile.offices?.length && <ul className="space-y-3">{profile.offices.map((office, index) => <li key={`${office.name}-${index}`} className="flex gap-2 text-sm"><MapPin className="mt-0.5 size-4 shrink-0" aria-hidden="true" /><span><strong className="block font-medium">{office.name}</strong><span className="text-ink-foreground/70">{[office.address, office.city, office.country].filter(Boolean).join(", ")}</span></span></li>)}</ul>}
      {profile.map_url && <a href={profile.map_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 text-sm underline"><Map className="size-4" />View location map</a>}
      {!!socials.length && <div className="flex flex-wrap gap-3">{socials.map(({ label, href, Icon }) => <a key={label} href={href} target="_blank" rel="noreferrer" aria-label={label} title={label} className="inline-flex items-center gap-2 text-sm text-ink-foreground/80 hover:text-ink-foreground"><Icon className="size-4" />{label}</a>)}</div>}
    </div>
  );
}
