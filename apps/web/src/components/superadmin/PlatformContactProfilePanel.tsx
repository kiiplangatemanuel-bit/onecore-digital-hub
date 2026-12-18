import { useEffect, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail, Phone, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { apiRequest, describeApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

type Office = { name: string; address: string; city: string; country: string };
type Profile = { phone: string; email: string | null; offices: Office[] };
type ProfileResponse = { profile: Profile; version: number; updated_at: string | null };

const emptyProfile: Profile = { phone: "", email: "", offices: [] };

export function PlatformContactProfilePanel({
  canRead,
  canManage,
}: {
  canRead: boolean;
  canManage: boolean;
}) {
  const queryClient = useQueryClient();
  const [profile, setProfile] = useState<Profile>(emptyProfile);
  const [reason, setReason] = useState("Updated OneCore public contact profile");
  const [saving, setSaving] = useState(false);
  const query = useQuery({
    queryKey: ["onecore-public-contact-profile"],
    queryFn: () => apiRequest<ProfileResponse>("/admin/public-site/profile"),
    enabled: canRead,
    retry: false,
  });

  useEffect(() => {
    if (query.data?.profile) setProfile(query.data.profile);
  }, [query.data]);

  function updateOffice(index: number, patch: Partial<Office>) {
    setProfile((current) => ({
      ...current,
      offices: current.offices.map((office, officeIndex) =>
        officeIndex === index ? { ...office, ...patch } : office,
      ),
    }));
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
          offices: profile.offices.map((office) => ({
            ...office,
            name: office.name.trim(),
            address: office.address.trim(),
            city: office.city.trim(),
            country: office.country.trim(),
          })),
          reason: reason.trim(),
        },
      });
      toast.success("OneCore public contact details updated");
      await queryClient.invalidateQueries({ queryKey: ["onecore-public-contact-profile"] });
      await queryClient.invalidateQueries({ queryKey: ["onecore-public-contact"] });
    } catch (error) {
      toast.error(describeApiError(error));
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="space-y-4 rounded-xl border bg-card p-5">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-primary">
          OneCore platform identity
        </p>
        <h3 className="mt-1 text-xl font-bold">Public contact details</h3>
        <p className="mt-1 text-sm text-muted-foreground">
          Manage OneCore’s own phone, email and office locations. These details are separate from
          every customer tenant’s branding and contact information.
        </p>
      </div>

      {!canRead ? (
        <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
          Your platform role cannot view or update these settings.
        </p>
      ) : query.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          Loading saved contact details…
        </p>
      ) : query.error ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive/40 p-4 text-sm text-destructive"
        >
          {describeApiError(query.error)}
        </p>
      ) : (
        <form onSubmit={(event) => void save(event)} className="space-y-5">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="onecore-contact-phone">Main phone</Label>
              <div className="relative">
                <Phone
                  className="absolute left-3 top-3 size-4 text-muted-foreground"
                  aria-hidden="true"
                />
                <Input
                  id="onecore-contact-phone"
                  className="pl-9"
                  type="tel"
                  maxLength={40}
                  value={profile.phone}
                  disabled={!canManage}
                  onChange={(event) =>
                    setProfile((value) => ({ ...value, phone: event.target.value }))
                  }
                />
              </div>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="onecore-contact-email">Public email</Label>
              <div className="relative">
                <Mail
                  className="absolute left-3 top-3 size-4 text-muted-foreground"
                  aria-hidden="true"
                />
                <Input
                  id="onecore-contact-email"
                  className="pl-9"
                  type="email"
                  maxLength={254}
                  value={profile.email ?? ""}
                  disabled={!canManage}
                  onChange={(event) =>
                    setProfile((value) => ({ ...value, email: event.target.value }))
                  }
                />
              </div>
            </div>
          </div>

          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h4 className="font-semibold">Office locations</h4>
                <p className="text-xs text-muted-foreground">
                  Add only addresses approved for public display.
                </p>
              </div>
              {canManage && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    setProfile((value) => ({
                      ...value,
                      offices: [
                        ...value.offices,
                        { name: "", address: "", city: "", country: "Kenya" },
                      ],
                    }))
                  }
                  disabled={profile.offices.length >= 10}
                >
                  <Plus className="size-4" /> Add location
                </Button>
              )}
            </div>
            {!profile.offices.length && (
              <p className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
                No public office locations configured.
              </p>
            )}
            {profile.offices.map((office, index) => (
              <fieldset key={index} className="grid gap-3 rounded-lg border p-4 sm:grid-cols-2">
                <legend className="sr-only">Office location {index + 1}</legend>
                <div className="space-y-1.5">
                  <Label htmlFor={`office-name-${index}`}>Location name</Label>
                  <Input
                    id={`office-name-${index}`}
                    required
                    minLength={2}
                    maxLength={100}
                    value={office.name}
                    disabled={!canManage}
                    onChange={(event) => updateOffice(index, { name: event.target.value })}
                    placeholder="Head office"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor={`office-country-${index}`}>Country</Label>
                  <Input
                    id={`office-country-${index}`}
                    required
                    minLength={2}
                    maxLength={100}
                    value={office.country}
                    disabled={!canManage}
                    onChange={(event) => updateOffice(index, { country: event.target.value })}
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor={`office-address-${index}`}>Street / postal address</Label>
                  <Input
                    id={`office-address-${index}`}
                    required
                    minLength={5}
                    maxLength={500}
                    value={office.address}
                    disabled={!canManage}
                    onChange={(event) => updateOffice(index, { address: event.target.value })}
                    placeholder="Building, street or postal address"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor={`office-city-${index}`}>City / town</Label>
                  <Input
                    id={`office-city-${index}`}
                    maxLength={100}
                    value={office.city}
                    disabled={!canManage}
                    onChange={(event) => updateOffice(index, { city: event.target.value })}
                  />
                </div>
                {canManage && (
                  <div className="flex items-end sm:justify-end">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="text-destructive"
                      onClick={() =>
                        setProfile((value) => ({
                          ...value,
                          offices: value.offices.filter((_, officeIndex) => officeIndex !== index),
                        }))
                      }
                    >
                      <Trash2 className="size-4" /> Remove location
                    </Button>
                  </div>
                )}
              </fieldset>
            ))}
          </div>

          {canManage && (
            <div className="flex flex-wrap items-end justify-between gap-3 border-t pt-4">
              <div className="space-y-1.5">
                <Label htmlFor="contact-change-reason">Change reason (audit record)</Label>
                <Input
                  id="contact-change-reason"
                  required
                  minLength={5}
                  maxLength={500}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                />
              </div>
              <Button type="submit" disabled={saving}>
                {saving ? "Saving…" : "Save public contacts"}
              </Button>
            </div>
          )}

          {query.data?.version ? (
            <p className="text-xs text-muted-foreground">
              Saved version {query.data.version}
              {query.data.updated_at
                ? ` · ${new Date(query.data.updated_at).toLocaleString()}`
                : ""}
            </p>
          ) : null}
        </form>
      )}
    </section>
  );
}
