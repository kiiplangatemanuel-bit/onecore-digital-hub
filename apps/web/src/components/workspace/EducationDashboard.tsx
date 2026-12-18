import { Link } from "@tanstack/react-router";
import {
  ArrowRight,
  BookOpen,
  Building2,
  Calendar,
  GraduationCap,
  ShieldCheck,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { WorkspaceProductProfile } from "@/lib/product-centre";
import { EducationModuleWorkspace } from "@/components/workspace/EducationModuleWorkspace";

type Props = {
  profile: WorkspaceProductProfile;
  role?: string;
};

export function educationHomePortalSection(
  role: string | undefined,
  enabledModules: string[],
  visibleModuleKeys: string[],
): string | null {
  const normalized = (role ?? "").trim().toLowerCase();
  const candidate = ["student", "school_student"].includes(normalized)
    ? "edu.student_portal"
    : ["parent", "guardian", "school_guardian"].includes(normalized)
      ? "edu.parent_portal"
      : ["teacher", "school_teacher"].includes(normalized)
        ? "edu.teacher_portal"
        : null;
  return candidate && enabledModules.includes(candidate) && visibleModuleKeys.includes(candidate)
    ? candidate
    : null;
}

export function EducationDashboard({ profile, role }: Props) {
  const terminology = profile.terminology;
  const personalPortalSection = educationHomePortalSection(
    role,
    profile.enabled_education_modules,
    profile.visible_modules.map((module) => module.key),
  );
  const roleCanOpenPersonalPortal = personalPortalSection !== null;

  if (roleCanOpenPersonalPortal && personalPortalSection) {
    return (
      <div className="space-y-4" data-testid="education-role-portal">
        <header className="rounded-xl border bg-card p-4 sm:p-5">
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">
            {profile.display_name || "Organisation portal"}
          </p>
          <h2 className="mt-1 text-xl font-semibold">
            {personalPortalSection === "edu.student_portal"
              ? "My student dashboard"
              : personalPortalSection === "edu.parent_portal"
                ? "Parent and guardian dashboard"
                : "Teaching workspace"}
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Your information and available services are limited to your organisation membership and assigned role.
          </p>
        </header>
        <EducationModuleWorkspace
          profile={profile}
          sectionKey={personalPortalSection}
          role={role}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6" data-testid="education-workspace-dashboard">
      {/* Institution Branded Banner (no gradient slop; single-accent clean surface) */}
      <div className="overflow-hidden rounded-xl border bg-card">
        <div
          className="h-1.5 w-full"
          style={{ backgroundColor: profile.primary_color || "#b91c2b" }}
          aria-hidden="true"
        />
        <div className="flex flex-wrap items-start justify-between gap-4 p-6">
          <div className="space-y-1">
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">
              {profile.product_name} · {profile.institution_type_label}
            </p>
            <h2 className="text-2xl font-bold tracking-tight">
              {profile.display_name || "Institution Workspace"}
            </h2>
            <p className="text-sm text-muted-foreground">
              Tailored workspace for {terminology.cohorts}, {terminology.periods}, and{" "}
              {terminology.assessment.toLowerCase()}.
            </p>
          </div>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-2 rounded-lg border bg-muted/20 px-4 py-3 text-xs sm:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">Academic Year</dt>
              <dd className="font-semibold text-foreground">{profile.academic_year_label}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Grading Scale</dt>
              <dd className="font-semibold uppercase text-foreground">{profile.grading_system}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Package</dt>
              <dd className="font-semibold capitalize text-foreground">{profile.package_code}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Your Role</dt>
              <dd className="font-semibold capitalize text-foreground">
                {(role || "member").replaceAll("_", " ")}
              </dd>
            </div>
          </dl>
        </div>
      </div>

      {/* Institution Terminology Summary Cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <article className="rounded-xl border bg-card p-4">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="text-xs font-medium">{terminology.learners} Registry</span>
            <GraduationCap className="size-4" aria-hidden="true" />
          </div>
          <p className="mt-2 text-lg font-semibold text-foreground">{terminology.cohorts}</p>
          <p className="mt-1 text-xs text-muted-foreground">{terminology.curriculum}</p>
        </article>

        <article className="rounded-xl border bg-card p-4">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="text-xs font-medium">Academic Cycle</span>
            <Calendar className="size-4" aria-hidden="true" />
          </div>
          <p className="mt-2 text-lg font-semibold text-foreground">{terminology.periods}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            Year {profile.academic_year_label} active
          </p>
        </article>

        <article className="rounded-xl border bg-card p-4">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="text-xs font-medium">Evaluation &amp; Awards</span>
            <BookOpen className="size-4" aria-hidden="true" />
          </div>
          <p className="mt-2 text-lg font-semibold text-foreground">{terminology.assessment}</p>
          <p className="mt-1 text-xs text-muted-foreground">{terminology.instructors}</p>
        </article>

        <article className="rounded-xl border bg-card p-4">
          <div className="flex items-center justify-between text-muted-foreground">
            <span className="text-xs font-medium">Enabled Modules</span>
            <ShieldCheck className="size-4" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-bold tabular-nums text-foreground">
            {profile.visible_modules.length}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Scoped to {profile.institution_type_label}
          </p>
        </article>
      </div>

      {/* Dynamic Grouped Module Navigation */}
      {profile.navigation_groups.length === 0 ? (
        <div className="rounded-xl border border-dashed p-6 text-center text-sm text-muted-foreground">
          No Education modules are currently assigned to your account role. Contact your
          organization administrator.
        </div>
      ) : (
        <div className="space-y-6">
          {profile.navigation_groups.map((group) => (
            <section key={group.key} className="space-y-3" aria-label={group.name}>
              <div className="flex items-center gap-2 border-b pb-2">
                <Building2 className="size-4 text-primary" aria-hidden="true" />
                <h3 className="text-base font-semibold">
                  {group.code}. {group.name}
                </h3>
              </div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {group.items.map((mod) => (
                  <article
                    key={mod.key}
                    className="flex flex-col justify-between rounded-xl border bg-card p-4 shadow-elevated"
                  >
                    <div>
                      <p className="text-[11px] font-medium text-muted-foreground">
                        {mod.mandatory ? "Core foundation" : group.name}
                      </p>
                      <h4 className="mt-1 font-semibold text-foreground">{mod.nav_label}</h4>
                      <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                        {mod.description}
                      </p>
                    </div>
                    <div className="mt-4">
                      <Button variant="outline" size="sm" asChild>
                        <Link
                          to="/app/$module"
                          params={{ module: mod.runtime_module }}
                          search={{ section: mod.key }}
                        >
                          Open {mod.nav_label} <ArrowRight />
                        </Link>
                      </Button>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
