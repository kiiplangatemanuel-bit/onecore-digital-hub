# Onecore Digital Hub

LOVABLE MASTER PROMPT — ONECORE SINGLE-DOMAIN FRONTEND REDESIGN



Project



OneCore Technologies Ltd — Unified Digital Ecosystem



Redesign and implement the OneCore frontend as a unified, professional, enterprise-grade platform operating under one canonical website:



https://onecore.co.ke



The objective is to eliminate independent public portals and bring all OneCore services, applications, dashboards, and supporting features into one cohesive website using internal routes.



Do not create separate portal websites or separate portal domains.



1. Single-domain architecture



All modules must operate under the main OneCore domain.



Use the following internal route structure:



Module| Route

Corporate website| "/"

Products| "/products"

Solutions| "/solutions"

Pricing| "/pricing"

Login| "/login"

Registration| "/register"

Authentication| "/auth/*"

Customer workspace| "/app/*"

Account settings| "/app/settings/*"

Organization management| "/app/organization/*"

Developers| "/developers/*"

Documentation| "/docs/*"cvg

Support| "/support/*"

System status| "/status/*"

File management| "/files/*"

Partners| "/partners/*"

Community| "/community/*"

Careers| "/careers/*"

Trust and security| "/trust/*"

Events| "/events/*"

Search| "/search"

Backend API| "/api/v1/*"

Superadmin| "/superadmin/*"



All navigation between these modules must use internal routes on "onecore.co.ke".



2. Superadmin — hidden from public



Implement a complete Superadmin interface, but do not display it anywhere on the public-facing website.



Specific requirements:



- Do not display Superadmin in the public navigation bar.

- Do not display it in the footer.

- Do not include it in public menus, dropdowns, cards, search results, or public sitemap navigation.

- Do not show a Superadmin login button on the public website.

- Do not expose Superadmin links on customer dashboards.

- Do not display administrative routes in public-facing promotional content.

- Do not create a separate Superadmin domain or portal.



The administrator will manually enter the internal route:



"https://onecore.co.ke/superadmin/login"



After authentication, authorized administrators should access:



"https://onecore.co.ke/superadmin/dashboard"



Build the following administrative sections:



- Platform overview and analytics.

- User and account management.

- Tenant and organization management.

- Roles and permissions.

- Subscription and billing management.

- Financial and transaction oversight.

- System configuration.

- Application and module management.

- API and integration monitoring.

- Security and audit logs.

- Support oversight.

- Platform health and operational monitoring.

- Administrative notifications.



Critical security requirement



Hiding the Superadmin URL is a navigation and visibility requirement, NOT an authentication or security mechanism.



Enforce security on the backend:



- Require authenticated administrator accounts.

- Enforce server-side role-based access control.

- Use dedicated Superadmin permissions.

- Require MFA for privileged accounts.

- Deny access to unauthorized users, even when they manually enter the URL.

- Protect all administrative APIs and database operations.

- Enforce tenant isolation.

- Record privileged actions in immutable audit logs.

- Apply secure session management and appropriate rate limiting.

- Never rely on frontend route protection alone.



Unauthorized users must receive an appropriate 403 response or be redirected to authentication. They must never see administrative data.



3. Public website frontend



Create a polished corporate website for OneCore Technologies Ltd.



The public experience should include:



- Modern homepage.

- Company introduction.

- Products and services.

- Business solutions.

- Pricing and plans.

- Customer registration and login.

- Developers and API resources.

- Documentation and guides.

- Support and help centre.

- Trust and security information.

- Community.

- Events.

- Careers.

- Partners.

- System status.



Use a consistent design system across every section.



The public website must feel like one unified technology company rather than a collection of disconnected websites.



4. Customer application



Create a unified customer application under "/app/*".



Include:



- Customer dashboard.

- Organization workspace.

- Product and service access.

- Subscription management.

- Billing and invoices.

- Account settings.

- User management.

- Team permissions.

- Notifications.

- Support tickets.

- Files and documents.

- Reports and analytics.

- Integrations.



Support both public visitors and authenticated users.



Public visitors should be able to browse public information without logging in. Protected features must require authentication and the correct permissions.



5. Frontend and backend functionality



This is not a static UI design exercise.



Every functional frontend module must connect to its corresponding backend API and real database operations.



Requirements:



- Integrate with the existing OneCore backend.

- Use the existing database schema where appropriate.

- Implement real authentication and session handling.

- Connect forms to working APIs.

- Implement real create, read, update and delete operations where applicable.

- Implement loading, success, empty and error states.

- Validate inputs on both frontend and backend.

- Display real data rather than demonstration or hardcoded dashboard statistics.

- Enforce permissions on the backend.

- Implement responsive navigation and protected routes.

- Ensure every visible action performs its intended function.



Do not replace existing working backend functionality with mock implementations.



If an API or integration is not yet available, identify it clearly and create the appropriate integration interface without pretending that the functionality is operational.



6. Design and user experience



Use a premium enterprise technology design.



Design direction:



- Clean and modern.

- Professional typography.

- Consistent spacing.

- Clear information hierarchy.

- Responsive layouts.

- Accessible components.

- Consistent buttons, forms, cards and navigation.

- Professional dashboard layouts.

- Light and dark mode support.

- Mobile-first responsiveness.



The public website, customer workspace, developer resources and administration interface must share a consistent OneCore visual identity while having appropriate layouts for their different purposes.



7. Navigation structure



Create a unified navigation system.



Public header:



- Home

- Products

- Solutions

- Pricing

- Developers

- Documentation

- Support

- Company

- Login

- Get Started



Company dropdown:



- About OneCore

- Partners

- Careers

- Community

- Events

- Trust and Security

- System Status



Authenticated customer navigation:



- Overview

- Workspace

- Products

- Organization

- Billing

- Reports

- Support

- Settings



Superadmin navigation:



- Only inside the protected "/superadmin/*" environment.

- Never exposed through public navigation.



8. Technical implementation requirements



- Use the existing project framework and established coding conventions.

- Preserve existing functional components and backend integrations.

- Use reusable components and shared design tokens.

- Implement centralized route management.

- Use internal navigation instead of cross-domain portal links.

- Ensure authentication redirects work correctly.

- Preserve existing API contracts unless changes are necessary and coordinated.

- Protect private files and administrative resources.

- Ensure correct SEO metadata for public pages.

- Exclude private application and administrative routes from public indexing.

- Configure appropriate error pages and fallback routes.



9. Testing and acceptance criteria



Do not consider the redesign complete until these checks pass:



1. All public modules load under "https://onecore.co.ke".

2. No independent portal URLs are required for navigation.

3. Superadmin is absent from all public navigation and public-facing pages.

4. Manually entering "/superadmin/login" opens the protected administrator login flow.

5. Unauthorized users cannot access Superadmin dashboards or APIs.

6. Authorized administrators can access all permitted administrative functions.

7. Customer authentication and workspace access work correctly.

8. Frontend forms perform real backend operations.

9. Existing database records display correctly.

10. Tenant isolation and role-based permissions are enforced.

11. Responsive layouts work on mobile, tablet and desktop.

12. All links, buttons, menus and forms work.

13. No demonstration data is presented as live production data.

14. Existing working functionality is preserved.

15. Production builds and deployment smoke tests pass.



10. Implementation instruction



First inspect the existing OneCore repository, route structure, components, APIs, authentication, database integrations and deployment configuration.



Then implement the redesign incrementally without destroying existing functionality.



Prioritize:



1. Unified single-domain routing.

2. Shared navigation and layout.

3. Public website.

4. Customer workspace.

5. Hidden, protected Superadmin environment.

6. Backend integration.

7. Security and access control.

8. Testing and production readiness.



Do not stop after generating attractive mockup screens.



Deliver a complete, responsive, functional OneCore frontend with working routes, real API integration, protected administrative access and a consistent experience across the entire ecosystem.



Final objective: OneCore is one unified website, one public domain, one cohesive user experience, with all modules accessible through internal routes and Superadmin implemented privately without public visibility.

This project was built with [Lovable](https://lovable.dev).

**Live app**: https://onecore-digital-hub.lovable.app

## Build with Lovable

Continue developing this project in the [Lovable editor](https://lovable.dev/projects/d28c2c74-1aa9-47a0-bedf-6688dfef22f6).

- **Ship faster**: describe what you want to build and Lovable handles the code.
- **Stay in sync**: every change made in Lovable is committed straight to this repository.
- **Full ownership**: this code is yours. Push to `main` on GitHub and your changes sync back into Lovable, ready for your next prompt.

## Development

Prefer working locally? You need Node.js and npm — [install with nvm](https://github.com/nvm-sh/nvm#installing-and-updating).

```sh
git clone <this-repository-url>
cd <repository-name>
npm i
npm run dev
```
