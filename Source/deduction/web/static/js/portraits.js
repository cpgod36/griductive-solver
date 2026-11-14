/**
 * Graphic asset mapper for character portraits and occupation icons.
 *
 * To attach custom PNG/SVG portraits, place files under
 * `static/assets/portraits/` and add an entry in `CUSTOM_PORTRAITS` keyed by
 * lowercase occupation or character name.
 */
(function (global) {
  "use strict";

  const SPRITE_URL = "/static/assets/icons/occupations.svg";

  // Optional custom image overrides: { "tailor": "/static/assets/portraits/tailor.png" }
  const CUSTOM_PORTRAITS = {};

  const OCCUPATION_ALIASES = {
    tailor: "occ-tailor",
    driver: "occ-driver",
    florist: "occ-florist",
    mechanic: "occ-mechanic",
    singer: "occ-singer",
    fisher: "occ-fisher",
    banker: "occ-banker",
    nurse: "occ-nurse",
    writer: "occ-writer",
    cook: "occ-cook",
    chef: "occ-cook",
    baker: "occ-cook",
    detective: "occ-detective",
    investigator: "occ-detective",
    teacher: "occ-teacher",
    librarian: "occ-teacher",
    guard: "occ-guard",
    officer: "occ-guard",
    artist: "occ-artist",
    painter: "occ-artist",
    doctor: "occ-nurse",
  };

  function resolveSymbolId(occupation) {
    const key = String(occupation || "").trim().toLowerCase();
    return OCCUPATION_ALIASES[key] || "occ-default";
  }

  function createAvatarElement(character) {
    const wrapper = document.createElement("div");
    wrapper.className = "card-avatar";

    const occKey = String(character.occupation || "").trim().toLowerCase();
    const nameKey = String(character.name || "").trim().toLowerCase();
    const customSrc = CUSTOM_PORTRAITS[nameKey] || CUSTOM_PORTRAITS[occKey];

    if (customSrc) {
      const img = document.createElement("img");
      img.src = customSrc;
      img.alt = `${character.name} (${character.occupation})`;
      img.className = "card-avatar__img";
      wrapper.appendChild(img);
      return wrapper;
    }

    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "card-avatar__svg");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", `${SPRITE_URL}#${resolveSymbolId(character.occupation)}`);
    svg.appendChild(use);
    wrapper.appendChild(svg);
    return wrapper;
  }

  global.GriductivePortraits = {
    SPRITE_URL,
    createAvatarElement,
    resolveSymbolId,
  };
})(window);
