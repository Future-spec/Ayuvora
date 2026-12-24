# Ayuvora frontend

The infectious-disease response sandbox is a local, static prototype available before or after CSV analysis. It covers dengue, malaria, influenza, COVID-19, and cholera with general prevention, care, and warning-sign information. It does not use an AI agent, diagnose illness, or connect to real-time case surveillance. Uploaded example outbreak reports are synthetic and must not be presented as current real-world case counts.

Use an official local public-health source for current outbreak information and a healthcare professional for medical care. The sandbox links to WHO and CDC disease guidance.

Run the frontend with `npm run dev`, and check it with `npm run lint` and `npm run build`.

## React + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend using TypeScript with type-aware lint rules enabled. Check out the [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts) for information on how to integrate TypeScript and [`typescript-eslint`](https://typescript-eslint.io) in your project.
