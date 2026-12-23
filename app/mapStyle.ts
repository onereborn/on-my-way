import type {
  ExpressionSpecification,
  LayerSpecification,
  StyleSpecification,
} from "maplibre-gl";

// How the map looks. Change a colour here, or delete a layer below to hide it.
const lightMap = {
  land: "#f3f3f1", // LeafletMap shows the same colour while the map loads
  parks: "#e6e8e3",
  roads: "#ffffff",
  borders: "#b3b3b3",
  roadNames: "#595959",
  placeNames: "#111111",
  aroundNames: "#ffffff",
  waterBase: "#ffffff",
  waterStrength: 0.23, // 0 is all waterBase, 1 is the site's full accent colour
};
const darkMap: typeof lightMap = {
  land: "#232323",
  parks: "#283028",
  roads: "#3d3d3d",
  borders: "#707070",
  roadNames: "#a8a8a8",
  placeNames: "#ededed",
  aroundNames: "#181818",
  waterBase: "#181818",
  waterStrength: 0.35,
};

export function mapStyle(accent: string, dark: boolean): StyleSpecification {
  const colours = dark ? darkMap : lightMap;
  const { land, parks, borders, roadNames, aroundNames, waterBase, waterStrength } = colours;
  const water: ExpressionSpecification = [
    "interpolate", ["linear"], waterStrength, 0, waterBase, 1, accent,
  ];

  return {
    version: 8,
    // Free map data with no key. It adds the credit it needs by itself.
    sources: { map: { type: "vector", url: "https://tiles.openfreemap.org/planet" } },
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    // Drawn from the bottom up.
    layers: [
      { id: "land", type: "background", paint: { "background-color": land } },
      {
        id: "parks",
        type: "fill",
        source: "map",
        "source-layer": "park",
        filter: ["==", ["geometry-type"], "Polygon"],
        paint: { "fill-color": parks },
      },
      {
        id: "water",
        type: "fill",
        source: "map",
        "source-layer": "water",
        filter: ["!=", ["get", "brunnel"], "tunnel"],
        paint: { "fill-color": water },
      },
      {
        id: "rivers",
        type: "line",
        source: "map",
        "source-layer": "waterway",
        paint: { "line-color": water },
      },
      road(colours, "small-roads", ["minor", "service", "track"], 12, [13, 1.8, 20, 20]),
      road(colours, "main-roads", ["trunk", "primary", "secondary", "tertiary"], 8, [10, 2, 20, 20]),
      road(colours, "motorways", ["motorway"], 5, [6, 1.3, 20, 30]),
      {
        id: "borders",
        type: "line",
        source: "map",
        "source-layer": "boundary",
        filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
        paint: { "line-color": borders },
      },
      {
        id: "road-names",
        type: "symbol",
        source: "map",
        "source-layer": "transportation_name",
        minzoom: 12.2,
        filter: ["in", ["get", "class"], ["literal", ["trunk", "primary", "secondary", "tertiary"]]],
        layout: {
          "symbol-placement": "line",
          "text-field": nameWith(" "),
          "text-font": ["Noto Sans Regular"],
          "text-size": 13,
        },
        paint: { "text-color": roadNames, "text-halo-color": aroundNames, "text-halo-width": 1 },
      },
      names(colours, "villages", "village", 9, [7, 10, 11, 12]),
      names(colours, "towns", "town", 6, [7, 12, 11, 14]),
      names(colours, "cities", "city", 3, [4, 11, 11, 18]),
      { ...names(colours, "countries", "country", 0, [2, 10, 5, 17]), maxzoom: 9 },
    ],
  };
}

// Sizes are [zoom, size, closer zoom, bigger size].
type Sizes = [number, number, number, number];

function road(
  { roads }: typeof lightMap,
  id: string,
  classes: string[],
  minzoom: number,
  width: Sizes,
): LayerSpecification {
  return {
    id,
    type: "line",
    source: "map",
    "source-layer": "transportation",
    minzoom,
    filter: [
      "all",
      ["in", ["get", "class"], ["literal", classes]],
      ["!=", ["get", "brunnel"], "tunnel"],
    ],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: {
      "line-color": roads,
      "line-width": ["interpolate", ["exponential", 1.4], ["zoom"], ...width],
    },
  };
}

function names(
  { placeNames, aroundNames }: typeof lightMap,
  id: string,
  kind: string,
  minzoom: number,
  size: Sizes,
): LayerSpecification {
  return {
    id,
    type: "symbol",
    source: "map",
    "source-layer": "place",
    minzoom,
    filter: ["==", ["get", "class"], kind],
    layout: {
      "symbol-sort-key": ["get", "rank"], // the biggest places win when names collide
      "text-field": nameWith("\n"),
      // Countries and their capitals are bold.
      "text-font": [
        "case",
        ["any", ["==", ["get", "class"], "country"], ["==", ["get", "capital"], 2]],
        ["literal", ["Noto Sans Bold"]],
        ["literal", ["Noto Sans Regular"]],
      ],
      "text-max-width": 8,
      "text-size": ["interpolate", ["linear"], ["zoom"], ...size],
    },
    paint: { "text-color": placeNames, "text-halo-color": aroundNames, "text-halo-width": 1 },
  };
}

// Places written in another alphabet get both names, like "Tokyo" and "東京".
function nameWith(gap: string): ExpressionSpecification {
  return [
    "case",
    ["has", "name:nonlatin"],
    ["concat", ["get", "name:latin"], gap, ["get", "name:nonlatin"]],
    ["coalesce", ["get", "name_en"], ["get", "name"]],
  ];
}
