# AGENTS.md - Context & Handoff Document
**Project:** Vaulted (MVP)
**Description:** A file-hosting and payment gateway application designed for digital artists. Creators upload high-res files into a secure vault. Clients view auto-generated watermarked previews and pay via Stripe. Upon payment, clients receive a secure, expiring link that dynamically streams the unwatermarked files as a ZIP archive preserving the creator's folder structure.

---

## 1. Technology Stack
*   **Backend Framework:** Django (Python)
*   **Frontend UI:** Tailwind CSS (via CDN for MVP) & Django Templates (MVT architecture)
*   **Database:** PostgreSQL (Hosted on Supabase)
*   **Payments:** Stripe (Test Mode / Sandbox)
*   **Key Libraries:** 
    *   `Pillow` (for auto-watermarking PNG/JPGs)
    *   `zipstream-ng` (for streaming ZIP downloads without memory spikes)
    *   `psycopg2-binary` (Postgres adapter)

---

## 2. Architectural Guidelines & Decisions

### Project Structure (Nested Apps)
The Django project utilizes vertical slicing with all custom apps nested inside an `apps/` directory to keep the root clean. 
*   **Crucial Routing Rule:** All app references in `settings.py` and cross-app imports MUST use the `apps.` prefix (e.g., `apps.accounts`, `from apps.vaults.models import Vault`).

### Core Apps (Vertical Slices)
1.  **`apps/accounts`**: Handles CustomUser, Profile, and Creator/Client authentication.
2.  **`apps/vaults`**: Handles the Creator Dashboard, Vaults, hierarchical Folders, Files, and generating watermarked previews.
3.  **`apps/payments`**: Handles the public-facing checkout UI, Stripe PaymentIntents, and Webhook processing.
4.  **`apps/downloads`**: Manages secure token validation, download attempt capping, and recursive ZIP streaming.

### Key Engineering Constraints
*   **ZIP Streaming (Crucial):** Never build ZIP files in memory or on disk. Use `zipstream-ng` with `ZIP_STORED` mode to dynamically stream the ZIP to the client via `StreamingHttpResponse` to prevent RAM/CPU spikes.
*   **Download Limits:** Do not use a one-shot boolean flag for downloads. Use `download_count` (capped at ~5) to allow clients to retry if their network drops.
*   **Stripe Math:** All financial fields (`price_cents`, `amount_cents`) are strictly stored as Integers (cents) to prevent float rounding errors.
*   **Security:** Vaults are accessed publicly via a `sharing_token` (UUID), never by sequential database IDs.

---

## 3. Current Progress State
*   **Database Configured:** Connected to Supabase (PostgreSQL).
*   **Models Migrated:** The physical ERD has been successfully translated into Django models and migrated to Supabase.
*   **Auth Configured:** `AUTH_USER_MODEL = 'accounts.CustomUser'` is active. 
*   **Base UI Ready:** `templates/base.html` (Tailwind layout + Navbar) and `templates/home.html` (Landing page) are complete and rendering correctly.