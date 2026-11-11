# Astryx in the xGraphify workspace

The project dashboard, project details, agent panel and knowledge graph use the official [Astryx Neutral theme](https://www.npmjs.com/package/@astryx/themes-neutral/v/0.7.9). The unmodified generated theme and its MIT license are in `integration/astryx/`. The dashboard loads them locally.

`workspace.css` and `astryx/graph.css` map the existing HTML to the theme’s semantic colors. `astryx/foundation.css` provides the small subset of spacing, control sizes and typography defaults shared by both views from [Astryx Core](https://www.npmjs.com/package/@astryx/core/v/0.7.9). The Latin Figtree font comes from [Fontsource](https://www.npmjs.com/package/@fontsource-variable/figtree/v/5.3.0) under the SIL Open Font License. Korean and other scripts use the system fallback.

The workspace follows the browser’s color preference. The graph also honors its existing Light, Dark and System choices. No external styles, fonts, scripts or build steps are needed. The preview server adds the graph styles only to the HTML response. The saved Graphify export, canvas data, project colors and relationship encodings stay intact.
