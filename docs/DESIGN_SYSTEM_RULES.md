# Vaulted — Design System & Codebase Rules

> A comprehensive rules document for integrating Figma designs with the Vaulted codebase via the Model Context Protocol (MCP).

---

## 1. Project Overview

**Vaulted** is a Django 6.1 digital content vault / storefront for creators. Creators upload files into nested vault/folder structures; buyers pay, receive a tokenized download link, and get a ZIP with the original directory tree. Uploaded files get watermarked low-res previews while originals stay locked.

| Layer | Stack |
|---|---|
| Backend | Python 3.14, Django 6.1 |
| Database | PostgreSQL (via `dj_database_url`) |
| Auth | Custom user model (`accounts.CustomUser`), email-based login |
| Payments | Gateway-agnostic (model stores `gateway_reference_id`) |
| Storage | S3-style paths (`originals/`, `previews/`, `avatars/`) |
| Frontend | **Not yet built** — templates dir is empty; Tailwind CSS is planned (per `structure.txt`) |

> [!IMPORTANT]
> The frontend (templates, static assets, CSS, JS) has **not been implemented yet**. All views are stub `# Create your views here.` placeholders. This rules doc therefore serves as the **canonical guide for how the frontend SHOULD be built** when translating Figma designs into code.

---

## 2. Token Definitions (Design Tokens)

### Current State
No design tokens exist in the codebase. There are no CSS files, no Tailwind config, no theme files, and no token transformation pipelines.

### Recommended Token Structure
Since `structure.txt` references "Global Tailwind templates folder", the project intends to use **Tailwind CSS**. Tokens should be defined in `tailwind.config.js`:

```js
// tailwind.config.js (to be created at project root)
module.exports = {
  content: [
    './templates/**/*.html',
  ],
  theme: {
    extend: {
      colors: {
        // Brand palette — map 1:1 from Figma variables
        primary:   { DEFAULT: '#...', 50: '#...', 100: '#...', /* ... */ 900: '#...' },
        secondary: { DEFAULT: '#...', 50: '#...', /* ... */ },
        surface:   '#...',
        error:     '#...',
        success:   '#...',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],  // match Figma type stack
        mono: ['JetBrains Mono', 'monospace'],
      },
      spacing: {
        // extend with any custom spacing from Figma's 4/8px grid
      },
      borderRadius: {
        // map Figma corner-radius tokens
      },
      boxShadow: {
        // map Figma effect styles (elevation tokens)
      },
    },
  },
  plugins: [],
}
```

### Rules for Token Usage
- **Never hardcode hex colors** in templates — always use Tailwind utility classes (`bg-primary`, `text-secondary-700`).
- **Map every Figma color variable** to a `tailwind.config.js` `colors` entry.
- **Map every Figma text style** to a Tailwind `fontSize` / `fontFamily` / `fontWeight` combination.
- **Spacing** must follow the Figma layout grid (likely 4px or 8px base). Extend Tailwind's spacing scale if needed.

---

## 3. Component Library

### Current State
No UI components exist. The `templates/` directory is empty.

### Planned Architecture (from `structure.txt`)
```
templates/
├── base.html                  # Global layout wrapper
├── home.html                  # Landing / home page
├── accounts/
│   ├── login.html
│   └── register.html
└── vaults/
    ├── dashboard.html         # Lists all vaults for a creator
    └── vault_detail.html      # Nested folders & files within a vault
```

### Rules for Component Implementation
- **Use Django template inheritance** — `base.html` is the root layout; all pages extend it via `{% extends "base.html" %}`.
- **Use `{% include %}` for reusable partials** — e.g., `components/button.html`, `components/card.html`, `components/modal.html`.
- **Component partials directory**: Create a `templates/components/` directory for shared UI components.
- **Naming convention**: `snake_case.html` for all template files.
- **One Figma component = one Django template partial** when feasible.

```
templates/
├── base.html
├── components/            # Reusable UI partials
│   ├── button.html
│   ├── card.html
│   ├── file_row.html
│   ├── folder_tree.html
│   ├── modal.html
│   ├── navbar.html
│   ├── avatar.html
│   └── pricing_badge.html
├── accounts/
├── vaults/
└── payments/
```

---

## 4. Frameworks & Libraries

### Backend
| Dependency | Version | Purpose |
|---|---|---|
| Django | 6.1.1 | Web framework |
| asgiref | 3.12.1 | ASGI support |
| sqlparse | 0.6.0 | SQL parsing |
| dj-database-url | (in settings) | Database URL config |
| python-dotenv | (in settings) | Env var loading |

### Frontend (Planned)
| Tool | Purpose |
|---|---|
| **Tailwind CSS** | Utility-first CSS framework (referenced in `structure.txt`) |

> [!NOTE]
> There is no `package.json`, no `tailwind.config.js`, no `postcss.config.js`, and no bundler (Webpack/Vite) in the repo yet. These need to be set up before implementing any Figma designs.

### Recommended Frontend Setup
```bash
# Initialize Node.js tooling at project root
npm init -y
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init
```

Or use **Tailwind CLI standalone** (no Node.js required):
```bash
# Download standalone CLI — avoids adding Node to a Python project
curl -sLO https://github.com/tailwindlabs/tailwindcss/releases/latest/download/tailwindcss-linux-x64
chmod +x tailwindcss-linux-x64
mv tailwindcss-linux-x64 tailwindcss
./tailwindcss -i ./static/src/input.css -o ./static/css/output.css --watch
```

---

## 5. Asset Management

### Storage Structure
```
media/
├── avatars/       # User profile images (Profile.avatar_path)
├── originals/     # High-res locked files (File.storage_path)
└── previews/      # Low-res watermarked previews (File.preview_path)
```

### Rules
- **`File.storage_path`** holds the S3/local path to the original asset — e.g., `originals/abc123.png`.
- **`File.preview_path`** holds the watermarked preview — e.g., `previews/abc123_wm.jpg`.
- **Preview status** is tracked via `File.preview_status` (`pending` → `completed` | `failed` | `not_applicable`).
- **Avatars** are stored at `Profile.avatar_path` — e.g., `avatars/user_42.jpg`.
- **Static assets** (CSS, JS, images used by the UI itself) go in `static/`, served via Django's `STATIC_URL = 'static/'`.
- **No CDN** is configured yet. When added, update `STATIC_URL` and `STORAGES` in `settings.py`.

### Figma-to-Code Asset Rules
- **Icons & illustrations** exported from Figma should be placed in `static/images/` or `static/icons/`.
- **Use SVG** for all icons — inline in templates or via `{% include %}`.
- **Use WebP** for raster images with PNG fallback.
- **Never put UI assets in `media/`** — that directory is for user-uploaded content only.

---

## 6. Icon System

### Current State
No icon system exists.

### Recommended Setup
```
static/
└── icons/
    ├── vault.svg
    ├── folder.svg
    ├── file.svg
    ├── download.svg
    ├── lock.svg
    ├── watermark.svg
    ├── payment.svg
    └── user.svg
```

### Rules
- **Export icons from Figma as SVG**, with `currentColor` for fill/stroke so they inherit text color via Tailwind.
- **Naming convention**: `kebab-case.svg` matching the Figma component name.
- **Usage in templates**:
  ```html
  {# Inline SVG for styling control #}
  {% include "icons/vault.svg" %}

  {# Or via <img> for static icons #}
  <img src="{% static 'icons/vault.svg' %}" alt="Vault" class="w-5 h-5">
  ```
- **Consider Heroicons** (Tailwind ecosystem) as the base icon set — supplement with custom Figma icons only where needed.

---

## 7. Styling Approach

### CSS Methodology
**Tailwind CSS** (utility-first) — no custom CSS methodology (BEM, SMACSS, etc.) needed.

### Rules
- **All styling via Tailwind utility classes** in HTML templates — avoid writing custom CSS unless absolutely necessary.
- **Global styles** go in a single `static/src/input.css` file:
  ```css
  @tailwind base;
  @tailwind components;
  @tailwind utilities;

  /* Minimal global overrides only */
  @layer base {
    body {
      @apply bg-surface text-gray-900 antialiased;
    }
  }
  ```
- **Responsive design** uses Tailwind breakpoints (`sm:`, `md:`, `lg:`, `xl:`) — mobile-first approach.
- **Dark mode** (if applicable): use Tailwind's `dark:` variant with `class` strategy in `tailwind.config.js`.
- **No CSS modules, no styled-components** — this is a server-rendered Django app.
- **`@apply` sparingly** — only for highly repeated patterns that can't be captured by a template partial.

---

## 8. Project Structure

```
vaulted-repo/
├── manage.py                    # Django management CLI
├── requirements.txt             # Python dependencies
├── .env                         # Environment secrets (DATABASE_URL, etc.)
├── .gitignore
├── structure.txt                # Architecture reference doc
│
├── vaulted/                     # Django project config
│   ├── __init__.py
│   ├── settings.py              # Central settings (DB, apps, auth)
│   ├── urls.py                  # Root URL dispatcher
│   ├── asgi.py
│   └── wsgi.py
│
├── apps/                        # Feature-sliced Django apps
│   ├── accounts/                # Slice 1: Auth & Profiles
│   │   ├── models.py            #   CustomUser (email login), Profile
│   │   ├── views.py             #   (stub)
│   │   └── ...
│   ├── vaults/                  # Slice 2–3: Content & Watermarking
│   │   ├── models.py            #   Vault, Folder (self-referencing tree), File
│   │   ├── views.py             #   (stub)
│   │   └── ...
│   ├── payments/                # Slice 4: Checkout & Webhooks
│   │   ├── models.py            #   Payment (gateway-agnostic)
│   │   └── ...
│   └── downloads/               # Slice 5: Delivery & ZIP streaming
│       ├── models.py            #   DownloadLink (token-based, expiring)
│       └── ...
│
├── templates/                   # Django HTML templates (empty — to be built)
├── static/                      # Static assets (CSS, JS, icons — to be created)
├── media/                       # User uploads (originals, previews, avatars)
└── docs/                        # Documentation & rules
    └── DESIGN_SYSTEM_RULES.md   # ← this file
```

### App Organization Rules
- **Each Django app = one business domain** (accounts, vaults, payments, downloads).
- **Apps live under `apps/`** with dotted names (`apps.accounts`, `apps.vaults`, etc.).
- **Models are the source of truth** — the data layer is well-defined; views/templates need to be built.
- **URL namespacing**: each app should register its own `urls.py` and be included in the root `vaulted/urls.py` with a namespace.

---

## 9. Data Model Reference (for Figma Design Mapping)

Understanding the data models is essential for designing screens. Here's what each Figma screen needs to display:

### User / Profile
| Field | Type | UI Usage |
|---|---|---|
| `email` | EmailField (unique) | Login, display |
| `role` | `creator` / `client` | Conditional UI (dashboard vs. storefront) |
| `display_name` | CharField | Public profile, navbar |
| `bio` | TextField | Profile page |
| `public_slug` | CharField | Public URL (`/creator/<slug>`) |
| `avatar_path` | CharField | Avatar image |

### Vault
| Field | Type | UI Usage |
|---|---|---|
| `title` | CharField | Card title, header |
| `description` | TextField | Detail page |
| `price_cents` | IntegerField | Pricing display (divide by 100) |
| `currency` | CharField(3) | Currency symbol |
| `status` | `pending`/`paid`/`released` | Status badge |
| `sharing_token` | UUID | Public share URL |

### Folder (self-referencing tree)
| Field | Type | UI Usage |
|---|---|---|
| `name` | CharField | Folder name in tree view |
| `parent_folder` | FK → self | Breadcrumb navigation, tree hierarchy |

### File
| Field | Type | UI Usage |
|---|---|---|
| `original_filename` | CharField | File name display |
| `file_type` | CharField | File type icon |
| `file_size_bytes` | BigIntegerField | "2.4 MB" display |
| `preview_status` | `pending`/`completed`/`failed`/`not_applicable` | Preview state indicator |
| `preview_path` | CharField | Thumbnail/preview image |

### Payment
| Field | Type | UI Usage |
|---|---|---|
| `amount_cents` | IntegerField | Receipt display |
| `status` | `initiated`/`succeeded`/`failed` | Payment status badge |
| `client_email` | EmailField | Guest checkout |

### DownloadLink
| Field | Type | UI Usage |
|---|---|---|
| `token` | CharField (URL-safe) | Download URL path segment |
| `expires_at` | DateTimeField | Countdown / expiry warning |
| `download_count` | IntegerField | Download counter |

---

## 10. Key Screens to Design (Figma → Code Mapping)

| Screen | Template Path | Key Data | Notes |
|---|---|---|---|
| **Home / Landing** | `templates/home.html` | — | Marketing page, CTA to register |
| **Login** | `templates/accounts/login.html` | email, password | Email-based auth |
| **Register** | `templates/accounts/register.html` | email, username, password, role | Role selector (creator/client) |
| **Creator Dashboard** | `templates/vaults/dashboard.html` | List of Vaults | Cards with title, price, status badge |
| **Vault Detail** | `templates/vaults/vault_detail.html` | Folders (tree), Files | Nested folder navigation, file list with previews |
| **Checkout** | `templates/payments/checkout.html` | Vault info, price, email input | Guest checkout support |
| **Download** | `templates/downloads/download.html` | DownloadLink, expiry, count | Token-verified access page |
| **Public Profile** | `templates/accounts/profile.html` | Profile, public Vaults | Creator storefront |

---

## 11. Figma-to-Code Translation Rules

### General
1. **Read Figma via MCP** (`get_design_context`) to extract layout, spacing, colors, and typography.
2. **Map Figma auto-layout** → Tailwind `flex` / `grid` utilities.
3. **Map Figma fill colors** → Tailwind color classes (must exist in `tailwind.config.js`).
4. **Map Figma text styles** → Tailwind `text-*`, `font-*`, `leading-*`, `tracking-*` classes.
5. **Map Figma spacing** → Tailwind `p-*`, `m-*`, `gap-*` classes.
6. **Map Figma corner radius** → Tailwind `rounded-*` classes.
7. **Map Figma shadows** → Tailwind `shadow-*` classes.

### Template Pattern
```html
{% extends "base.html" %}

{% block content %}
<div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
  {# Page content translated from Figma frame #}
</div>
{% endblock %}
```

### Dynamic Data Binding
```html
{# Vault card example #}
<div class="bg-white rounded-lg shadow p-6">
  <h2 class="text-lg font-semibold text-gray-900">{{ vault.title }}</h2>
  <p class="text-sm text-gray-500 mt-1">{{ vault.description|truncatewords:20 }}</p>
  <div class="mt-4 flex items-center justify-between">
    <span class="text-primary font-bold">
      ${{ vault.price_cents|divisibleby:100 }}
    </span>
    <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium
      {% if vault.status == 'released' %}bg-green-100 text-green-800
      {% elif vault.status == 'paid' %}bg-blue-100 text-blue-800
      {% else %}bg-yellow-100 text-yellow-800{% endif %}">
      {{ vault.get_status_display }}
    </span>
  </div>
</div>
```

---

## 12. Checklist Before Implementing Any Figma Design

- [ ] `tailwind.config.js` exists and has all Figma color/type/spacing tokens mapped
- [ ] `static/src/input.css` with Tailwind directives exists
- [ ] Tailwind build pipeline is configured (CLI or PostCSS)
- [ ] `base.html` layout template exists with `{% block content %}` and static file links
- [ ] `TEMPLATES['DIRS']` in `settings.py` includes `BASE_DIR / 'templates'`
- [ ] `STATICFILES_DIRS` in `settings.py` includes `BASE_DIR / 'static'`
- [ ] Icons exported from Figma as SVG with `currentColor`
- [ ] All app `urls.py` files created and included in root `urls.py`
