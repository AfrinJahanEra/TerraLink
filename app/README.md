# TerraLink frontend

React 19 + Vite + Tailwind CSS. The full project guide, including the folder tree, is in the [main README](../README.md#15-project-structure).

## Run it

```bash
npm install                 # in app/
npm install --prefix ../server/node   # local backend: workspace and photo API, email, Discord bot
npm run dev                 # http://localhost:5173 (also starts the local backend)
npm run lint
npm run build
```

Settings: copy `.env.example` to `app/.env` (browser settings, `VITE_` names) and `../server/.env.example` to `server/.env` (SMTP, Discord, Supabase).

## Where code goes

| Folder | Put here | Rule |
| --- | --- | --- |
| `src/app/` | Routes and page layouts | Only `main.jsx` imports it |
| `src/features/<name>/` | Everything for one feature. Pages at the folder root; `components/`, `hooks/`, `services/`, `utils/` inside | Other features may import only the files at its root |
| `src/store/` | Shared workspace state (`useApp`) and email automations | No feature imports |
| `src/shared/` | Building blocks used by several features | No feature or store imports |
| `src/domain/` | Pure business rules (statuses, roles, budget, schedule) | No browser code: the Discord bot uses these files too |
| `src/data/` | Seed data | Pure data |

Conventions:

- Import with the `@` alias (`@/shared/components/Button`) across folders and with `./` inside a folder.
- No `index.js` re-export files: they would stop Vite from splitting the code.
- Pages are loaded lazily in `src/app/App.jsx`. Heavy libraries (jsPDF, transformers, three) are imported only where they are used, with dynamic `import()` where possible.
- Components are PascalCase `.jsx` files; helpers and constants are camelCase `.js` files.
