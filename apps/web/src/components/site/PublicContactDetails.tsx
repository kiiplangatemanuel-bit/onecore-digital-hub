import { useQuery } from "@tanstack/react-query";
import { Mail, MapPin, Phone } from "lucide-react";
import { describeApiError, isApiConfigured, publicApiRequest } from "@/lib/api";

type Office = { name: string; address: string; city: string; country: string };
type Profile = { phone: string; email: string | null; offices: Office[] };

export function PublicContactDetails({ compact = false }: { compact?: boolean }) {
  const configured = isApiConfigured();
  const query = useQuery({
    queryKey: ["onecore-public-contact"],
    queryFn: () => publicApiRequest<Profile>("/public-site/profile"),
    enabled: configured,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });

  if (!configured) {
    return compact ? null : (
      <p className="text-sm text-muted-foreground">
        Configure the OneCore API to load current contact details.
      </p>
    );
  }
  if (query.isLoading)
    return <p className="text-sm text-muted-foreground">Loading contact details…</p>;
  if (query.error) {
    return (
      <p role="alert" className="text-sm text-destructive">
        Contact details are unavailable: {describeApiError(query.error)}
      </p>
    );
  }

  const profile = query.data ?? { phone: "", email: null, offices: [] };
  const hasDetails = !!(profile.phone || profile.email || profile.offices.length);
  if (!hasDetails) {
    return compact ? null : (
      <p className="text-sm text-muted-foreground">
        OneCore public contact details have not been configured yet.
      </p>
    );
  }

  return (
    <div className={compact ? "space-y-3" : "space-y-4"}>
      {(profile.phone || profile.email) && (
        <div className="space-y-2">
          {profile.phone && (
            <a
              href={`tel:${profile.phone.replace(/[^\d+]/g, "")}`}
              className="flex items-center gap-2 text-sm text-ink-foreground/80 hover:text-ink-foreground"
            >
              <Phone className="size-4 shrink-0" aria-hidden="true" />
              {profile.phone}
            </a>
          )}
          {profile.email && (
            <a
              href={`mailto:${profile.email}`}
              className="flex items-center gap-2 break-all text-sm text-ink-foreground/80 hover:text-ink-foreground"
            >
              <Mail className="size-4 shrink-0" aria-hidden="true" />
              {profile.email}
            </a>
          )}
        </div>
      )}
      {!!profile.offices?.length && (
        <ul className="space-y-3">
          {profile.offices.map((office, index) => (
            <li key={`${office.name}-${index}`} className="flex gap-2 text-sm">
              <MapPin className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <span>
                <strong className="block font-medium">{office.name}</strong>
                <span className="text-ink-foreground/70">
                  {[office.address, office.city, office.country].filter(Boolean).join(", ")}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
