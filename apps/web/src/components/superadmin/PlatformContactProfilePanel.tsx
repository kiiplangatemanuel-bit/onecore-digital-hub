import { useEffect, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail, MapPin, Phone, Plus, Trash2, Globe, Facebook, Music2, MessageCircle, Twitter } from "lucide-react";
import { toast } from "sonner";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Office = { name: string; address: string; city: string; country: string };
type Profile = {
  phone: string; alternate_phone: string; whatsapp: string; email: string | null;
  whatsapp_url: string; facebook_url: string; x_url: string; tiktok_url: string;
  website_url: string; map_url: string; postal_address: string;
  copyright_text: string; copyright_year_mode: "automatic" | "fixed";
  copyright_year: number | null; powered_by_text: string; offices: Office[];
};
type ProfileResponse = { profile: Partial<Profile>; version: number; updated_at: string | null };
const emptyProfile: Profile = {
  phone: "", alternate_phone: "", whatsapp: "", email: "", whatsapp_url: "",
  facebook_url: "", x_url: "", tiktok_url: "", website_url: "", map_url: "",
  postal_address: "", copyright_text: "All rights reserved.",
  copyright_year_mode: "automatic", copyright_year: null,
  powered_by_text: "Powered by OneCore", offices: [],
};
const urlFields = [
  ["whatsapp_url", "WhatsApp click-to-chat URL"],
  ["facebook_url", "Facebook page URL"],
  ["x_url", "X (Twitter) profile URL"],
  ["tiktok_url", "TikTok profile URL"],
  ["website_url", "Company website URL"],
  ["map_url", "Google Maps location URL"],
] as const;
const textFields = [
  ["phone", "Main company phone"],
  ["alternate_phone", "Alternative phone"],
  ["whatsapp", "WhatsApp phone number"],
  ["email", "Public Gmail / contact email"],
  ["postal_address", "Postal address"],
] as const;

export function PlatformContactProfilePanel({ canRead, canManage }: { canRead: boolean; canManage: boolean }) {
  const queryClient = useQueryClient();
  const [profile, setProfile] = useState<Profile>(emptyProfile);
  const [reason, setReason] = useState("Updated OneCore public contact and footer settings");
  const [saving, setSaving] = useState(false);
  const query = useQuery({
    queryKey: ["onecore-public-contact-profile"],
    queryFn: () => apiRequest<ProfileResponse>("/admin/public-site/profile"),
    enabled: canRead, retry: false,
  });
  useEffect(() => {
    if (query.data?.profile) setProfile({ ...emptyProfile, ...query.data.profile, offices: query.data.profile.offices ?? [] });
  }, [query.data]);
  const update = (key: keyof Profile, value: unknown) => setProfile(current => ({ ...current, [key]: value }));
  function updateOffice(index: number, patch: Partial<Office>) {
    setProfile(current => ({ ...current, offices: current.offices.map((office, i) => i === index ? { ...office, ...patch } : office) }));
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      await apiRequest("/admin/public-site/profile", {
        method: "PUT",
        body: {
          ...profile,
          email: profile.email?.trim() || null,
          whatsapp_url: profile.whatsapp_url?.trim() || null,
          facebook_url: profile.facebook_url?.trim() || null,
          x_url: profile.x_url?.trim() || null,
          tiktok_url: profile.tiktok_url?.trim() || null,
          website_url: profile.website_url?.trim() || null,
          map_url: profile.map_url?.trim() || null,
          copyright_year: profile.copyright_year_mode === "fixed" ? profile.copyright_year : null,
          offices: profile.offices.map(office => ({ ...office, name: office.name.trim(), address: office.address.trim(), city: office.city.trim(), country: office.country.trim() })),
          reason: reason.trim(),
        },
      });
      toast.success("Company contacts and footer settings saved");
      await queryClient.invalidateQueries({ queryKey: ["onecore-public-contact-profile"] });
      await queryClient.invalidateQueries({ queryKey: ["onecore-public-contact"] });
    } catch (error) { toast.error(describeApiError(error)); }
    finally { setSaving(false); }
  }
  const thisYear = new Date().getFullYear();
  const copyrightYear = profile.copyright_year_mode === "fixed" && profile.copyright_year ? profile.copyright_year : thisYear;
  const socialPreview = [
    { label: "WhatsApp", value: profile.whatsapp_url || (profile.whatsapp ? "https://wa.me/" + profile.whatsapp.replace(/\\D/g, "") : ""), Icon: MessageCircle },
    { label: "Facebook", value: profile.facebook_url, Icon: Facebook },
    { label: "X", value: profile.x_url, Icon: Twitter },
    { label: "TikTok", value: profile.tiktok_url, Icon: Music2 },
    { label: "Website", value: profile.website_url, Icon: Globe },
  ].filter(item => item.value);
  if (!canRead) return <section className="rounded-xl border p-5 text-sm text-muted-foreground">Your platform role cannot view or update company contact settings.</section>;
  if (query.isLoading) return <section className="rounded-xl border p-5 text-sm text-muted-foreground">Loading saved company settings…</section>;
  if (query.error) return <section role="alert" className="rounded-xl border border-destructive/40 p-5 text-sm text-destructive">{describeApiError(query.error)}</section>;

  return (
    <section className="space-y-5 rounded-xl border bg-card p-5">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wider text-primary">OneCore platform identity</p>
        <h3 className="mt-1 text-xl font-bold">Company contacts, social links & copyright</h3>
        <p className="mt-1 text-sm text-muted-foreground">Edit the public company contact channels, office locations and website footer. Changes are versioned and recorded in the platform audit log.</p>
      </header>
      <form onSubmit={event => void save(event)} className="space-y-6">
        <section className="space-y-3">
          <h4 className="font-semibold">Contact information</h4>
          <div className="grid gap-4 md:grid-cols-2">
            {textFields.map(([key, label]) => <div key={key} className="space-y-1.5">
              <Label htmlFor={key}>{label}</Label>
              <Input id={key} type={key === "email" ? "email" : key.includes("phone") || key === "whatsapp" ? "tel" : "text"} maxLength={key === "email" ? 254 : 500} value={String(profile[key] ?? "")} disabled={!canManage} onChange={event => update(key, event.target.value)} />
            </div>)}
          </div>
        </section>
        <section className="space-y-3">
          <h4 className="font-semibold">Social media, website & map links</h4>
          <div className="grid gap-4 md:grid-cols-2">
            {urlFields.map(([key, label]) => <div key={key} className="space-y-1.5">
              <Label htmlFor={key}>{label}</Label>
              <Input id={key} type="url" maxLength={2048} placeholder="https://" value={String(profile[key] ?? "")} disabled={!canManage} onChange={event => update(key, event.target.value)} />
            </div>)}
          </div>
          <p className="text-xs text-muted-foreground">Enter full HTTPS links. The WhatsApp phone number can also be used to generate a click-to-chat destination.</p>
        </section>
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div><h4 className="font-semibold">Office locations</h4><p className="text-xs text-muted-foreground">Only add addresses approved for public display.</p></div>
            {canManage && <Button type="button" variant="outline" size="sm" onClick={() => update("offices", [...profile.offices, { name: "", address: "", city: "", country: "Kenya" }])} disabled={profile.offices.length >= 10}><Plus className="size-4" /> Add location</Button>}
          </div>
          {profile.offices.map((office, index) => <fieldset key={index} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
            <legend className="sr-only">Office location {index + 1}</legend>
            {(["name", "address", "city", "country"] as const).map(field => <div key={field} className={field === "address" ? "space-y-1.5 sm:col-span-2" : "space-y-1.5"}>
              <Label htmlFor={`office-${field}-${index}`}>{field === "name" ? "Location name" : field === "address" ? "Street address" : field === "city" ? "City / town" : "Country"}</Label>
              <Input id={`office-${field}-${index}`} required={field !== "city"} minLength={field === "address" ? 5 : field === "city" ? 0 : 2} maxLength={500} value={office[field]} disabled={!canManage} onChange={event => updateOffice(index, { [field]: event.target.value })} />
            </div>)}
            {canManage && <div className="sm:col-span-2 sm:text-right"><Button type="button" variant="ghost" size="sm" className="text-destructive" onClick={() => update("offices", profile.offices.filter((_, i) => i !== index))}><Trash2 className="size-4" /> Remove location</Button></div>}
          </fieldset>)}
          {!profile.offices.length && <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">No public office locations configured.</p>}
        </section>
        <section className="space-y-3 border-t pt-5">
          <h4 className="font-semibold">Copyright & footer settings</h4>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-1.5"><Label htmlFor="copyright-text">Copyright statement</Label><Input id="copyright-text" maxLength={240} value={profile.copyright_text} disabled={!canManage} onChange={event => update("copyright_text", event.target.value)} /></div>
            <div className="space-y-1.5"><Label htmlFor="powered-by">Footer attribution</Label><Input id="powered-by" maxLength={120} value={profile.powered_by_text} disabled={!canManage} onChange={event => update("powered_by_text", event.target.value)} /></div>
            <div className="space-y-1.5"><Label htmlFor="copyright-mode">Copyright year</Label><select id="copyright-mode" className="h-10 w-full rounded-md border bg-background px-3" value={profile.copyright_year_mode} disabled={!canManage} onChange={event => update("copyright_year_mode", event.target.value)}><option value="automatic">Automatic current year</option><option value="fixed">Fixed year</option></select></div>
            {profile.copyright_year_mode === "fixed" && <div className="space-y-1.5"><Label htmlFor="copyright-year">Fixed year (2000–2100)</Label><Input id="copyright-year" type="number" min={2000} max={2100} value={profile.copyright_year ?? ""} disabled={!canManage} onChange={event => update("copyright_year", event.target.value ? Number(event.target.value) : null)} /></div>}
          </div>
          <div className="rounded-lg border bg-slate-950 px-5 py-4 text-center text-sm text-white">
            <p>© {copyrightYear} OneCore Digital Hub. {profile.copyright_text}</p>
            <p className="mt-1 text-xs text-slate-300">{profile.powered_by_text}</p>
          </div>
        </section>
        <section className="space-y-2 border-t pt-5">
          <h4 className="font-semibold">Public social links preview</h4>
          <div className="flex flex-wrap gap-3">{socialPreview.map(({ label, value, Icon }) => <a key={label} href={value} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 rounded-full border px-3 py-2 text-sm"><Icon className="size-4" />{label}</a>)}</div>
          {!socialPreview.length && <p className="text-sm text-muted-foreground">Social links will appear here after you add them.</p>}
        </section>
        {canManage && <div className="flex flex-wrap items-end justify-between gap-3 border-t pt-4">
          <div className="min-w-64 flex-1 space-y-1.5"><Label htmlFor="contact-change-reason">Change reason (audit record)</Label><Input id="contact-change-reason" required minLength={5} maxLength={500} value={reason} onChange={event => setReason(event.target.value)} /></div>
          <Button type="submit" disabled={saving}>{saving ? "Saving…" : "Save company settings"}</Button>
        </div>}
        {query.data?.version ? <p className="text-xs text-muted-foreground">Saved version {query.data.version}{query.data.updated_at ? ` · ${new Date(query.data.updated_at).toLocaleString()}` : ""}</p> : null}
      </form>
    </section>
  );
}
