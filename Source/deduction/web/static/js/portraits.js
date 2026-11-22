/**
 * Layered Character Generator & Portrait Mapper for Griductive Solver.
 *
 * Composes each character from 6 modular layers:
 *   1. body     (torso / profession attire)
 *   2. face     (face_male | face_female)
 *   3. beard    (beard_none | mustache | goatee | full | stubble — male only)
 *   4. hair     (4 male styles + 4 female styles)
 *   5. headgear (hats, caps, glasses, goggles, headset)
 *   6. tool     (occupation-specific tool / emblem badge)
 *
 * Supports:
 * - External layered SVG assets under `/static/assets/portraits/layers/<layer>/<id>.svg`
 *   when `USE_IMAGE_LAYERS = true` (enabled by default with 46 pre-generated SVG files).
 * - Built-in inline SVG vector fallback (64x64 viewBox) if a file is missing or `USE_IMAGE_LAYERS = false`.
 * - Single-image overrides via `CUSTOM_PORTRAITS` keyed by character name or occupation.
 */
(function (global) {
  "use strict";

  const SPRITE_URL = "/static/assets/icons/occupations.svg";
  const LAYER_BASE_URL = "/static/assets/portraits/layers";
  const LAYER_EXT = ".svg";

  // Enabled by default to composite SVG files from `/static/assets/portraits/layers/<layer>/<id>.svg`
  const USE_IMAGE_LAYERS = true;

  // Optional single-file overrides: { "cook": "/static/assets/portraits/cook.svg" }
  const CUSTOM_PORTRAITS = {};

  // Complete catalog of modular SVG design assets (46 total assets across 6 layers)
  const ASSET_CATALOG = {
    body: [
      { id: "body_suit", label: "Classic Suit & Tie", file: "body/body_suit.svg" },
      { id: "body_labcoat", label: "White Lab / Medical Coat", file: "body/body_labcoat.svg" },
      { id: "body_uniform", label: "Officer / Guard / Pilot Uniform", file: "body/body_uniform.svg" },
      { id: "body_apron", label: "Chef / Craft / Garden Apron over Shirt", file: "body/body_apron.svg" },
      { id: "body_workwear", label: "Heavy Work Jacket / Overalls", file: "body/body_workwear.svg" },
      { id: "body_scholar", label: "Scholar Vest / Tweed Cardigan", file: "body/body_scholar.svg" },
      { id: "body_artisan", label: "Artisan Tunic / rolled-sleeve Craft Shirt", file: "body/body_artisan.svg" },
      { id: "body_stage", label: "Formal Stage / Concert Attire", file: "body/body_stage.svg" },
    ],
    face: [
      { id: "face_male", label: "Male Base Head & Facial Features", file: "face/face_male.svg" },
      { id: "face_female", label: "Female Base Head & Facial Features", file: "face/face_female.svg" },
    ],
    beard: [
      { id: "beard_none", label: "Clean-shaven / None", file: null },
      { id: "beard_mustache", label: "Classic Detective / Handlebar Mustache", file: "beard/beard_mustache.svg" },
      { id: "beard_goatee", label: "Scholar / Artist Goatee", file: "beard/beard_goatee.svg" },
      { id: "beard_full", label: "Full Seafarer / Craftsman Beard", file: "beard/beard_full.svg" },
      { id: "beard_stubble", label: "Light Workman Stubble", file: "beard/beard_stubble.svg" },
    ],
    hair: [
      { id: "hair_m_parted", gender: "male", label: "Male Neat Side-Part", file: "hair/hair_m_parted.svg" },
      { id: "hair_m_short", gender: "male", label: "Male Short Crew Cut", file: "hair/hair_m_short.svg" },
      { id: "hair_m_slick", gender: "male", label: "Male Slicked-Back Noir Hair", file: "hair/hair_m_slick.svg" },
      { id: "hair_m_wavy", gender: "male", label: "Male Wavy / Tousled Hair", file: "hair/hair_m_wavy.svg" },
      { id: "hair_f_bob", gender: "female", label: "Female Classic Bob Cut", file: "hair/hair_f_bob.svg" },
      { id: "hair_f_bun", gender: "female", label: "Female High Professional Bun", file: "hair/hair_f_bun.svg" },
      { id: "hair_f_long", gender: "female", label: "Female Long Wavy Hair", file: "hair/hair_f_long.svg" },
      { id: "hair_f_ponytail", gender: "female", label: "Female Practical Ponytail", file: "hair/hair_f_ponytail.svg" },
    ],
    headgear: [
      { id: "head_none", label: "No Headgear", file: null },
      { id: "head_chef_hat", label: "Chef Toque / Baker Hat", file: "headgear/head_chef_hat.svg" },
      { id: "head_uniform_cap", label: "Peaked Officer / Captain / Pilot Cap", file: "headgear/head_uniform_cap.svg" },
      { id: "head_hardhat", label: "Engineer / Work Hardhat", file: "headgear/head_hardhat.svg" },
      { id: "head_beret", label: "Artist Beret", file: "headgear/head_beret.svg" },
      { id: "head_glasses", label: "Round Scholar / Jeweler Spectacles", file: "headgear/head_glasses.svg" },
      { id: "head_goggles", label: "Lab / Workshop Brass Goggles", file: "headgear/head_goggles.svg" },
      { id: "head_medical", label: "Medical Head Mirror / Nurse Cap", file: "headgear/head_medical.svg" },
      { id: "head_headset", label: "Telegraph / Operator Headset", file: "headgear/head_headset.svg" },
    ],
    tool: [
      { id: "tool_culinary", label: "Chef Knife / Rolling Pin / Ladle", file: "tool/tool_culinary.svg" },
      { id: "tool_security", label: "Shield Badge / Key / Lantern", file: "tool/tool_security.svg" },
      { id: "tool_navigation", label: "Helm Wheel / Compass / Anchor", file: "tool/tool_navigation.svg" },
      { id: "tool_wrench", label: "Heavy Wrench / Gear Spanner", file: "tool/tool_wrench.svg" },
      { id: "tool_electric", label: "Telegraph Key / Signal Lamp / Pliers", file: "tool/tool_electric.svg" },
      { id: "tool_medical", label: "Stethoscope / Medical Cross / Mortar", file: "tool/tool_medical.svg" },
      { id: "tool_science", label: "Lab Flask / Microscope / Telescope", file: "tool/tool_science.svg" },
      { id: "tool_nature", label: "Botanical Leaf / Pruning Shears / Flower", file: "tool/tool_nature.svg" },
      { id: "tool_book_pen", label: "Open Tome & Fountain Pen", file: "tool/tool_book_pen.svg" },
      { id: "tool_finance", label: "Ledger / Coin / Abacus / Ticket", file: "tool/tool_finance.svg" },
      { id: "tool_precision", label: "Loupe / Watch Gear / Gem", file: "tool/tool_precision.svg" },
      { id: "tool_textile", label: "Tailor Shears / Spool & Needle", file: "tool/tool_textile.svg" },
      { id: "tool_art_draft", label: "Paintbrush & Palette / Drafting Compass", file: "tool/tool_art_draft.svg" },
      { id: "tool_craft", label: "Carving Chisel / Pottery Vessel / Lantern", file: "tool/tool_craft.svg" },
      { id: "tool_music_voice", label: "Vintage Microphone / Conductor Baton", file: "tool/tool_music_voice.svg" },
      { id: "tool_instrument", label: "Musical Lyre / Keys / Flute", file: "tool/tool_instrument.svg" },
    ],
  };

  // Archetype presets used to build rules for all 132 professions cleanly
  const ARCHETYPES = {
    culinary: {
      body: "body_apron",
      headgear: "head_chef_hat",
      tool: "tool_culinary",
      beardPool: ["beard_none", "beard_mustache"],
      hairPoolM: ["hair_m_short", "hair_m_parted"],
      hairPoolF: ["hair_f_bun", "hair_f_ponytail"],
      symbol: "occ-cook",
    },
    food_trade: {
      body: "body_apron",
      headgear: "head_none",
      tool: "tool_culinary",
      beardPool: ["beard_mustache", "beard_full", "beard_stubble", "beard_none"],
      hairPoolM: ["hair_m_short", "hair_m_wavy"],
      hairPoolF: ["hair_f_bun", "hair_f_ponytail"],
      symbol: "occ-cook",
    },
    security: {
      body: "body_uniform",
      headgear: "head_uniform_cap",
      tool: "tool_security",
      beardPool: ["beard_none", "beard_mustache", "beard_stubble"],
      hairPoolM: ["hair_m_short", "hair_m_parted"],
      hairPoolF: ["hair_f_bun", "hair_f_bob"],
      symbol: "occ-guard",
    },
    detective: {
      body: "body_suit",
      headgear: "head_uniform_cap",
      tool: "tool_security",
      beardPool: ["beard_mustache", "beard_none", "beard_goatee"],
      hairPoolM: ["hair_m_slick", "hair_m_parted"],
      hairPoolF: ["hair_f_bob", "hair_f_bun"],
      symbol: "occ-detective",
    },
    custodian: {
      body: "body_workwear",
      headgear: "head_none",
      tool: "tool_security",
      beardPool: ["beard_stubble", "beard_mustache", "beard_none"],
      hairPoolM: ["hair_m_short", "hair_m_parted"],
      hairPoolF: ["hair_f_bun", "hair_f_ponytail"],
      symbol: "occ-guard",
    },
    navigation: {
      body: "body_uniform",
      headgear: "head_uniform_cap",
      tool: "tool_navigation",
      beardPool: ["beard_none", "beard_mustache", "beard_full"],
      hairPoolM: ["hair_m_short", "hair_m_parted"],
      hairPoolF: ["hair_f_bun", "hair_f_bob"],
      symbol: "occ-driver",
    },
    maritime: {
      body: "body_workwear",
      headgear: "head_goggles",
      tool: "tool_navigation",
      beardPool: ["beard_full", "beard_stubble", "beard_mustache"],
      hairPoolM: ["hair_m_short", "hair_m_wavy"],
      hairPoolF: ["hair_f_ponytail", "hair_f_bun"],
      symbol: "occ-fisher",
    },
    mechanic: {
      body: "body_workwear",
      headgear: "head_hardhat",
      tool: "tool_wrench",
      beardPool: ["beard_stubble", "beard_none", "beard_mustache"],
      hairPoolM: ["hair_m_short", "hair_m_parted"],
      hairPoolF: ["hair_f_ponytail", "hair_f_bun"],
      symbol: "occ-mechanic",
    },
    machinist: {
      body: "body_workwear",
      headgear: "head_goggles",
      tool: "tool_wrench",
      beardPool: ["beard_stubble", "beard_mustache", "beard_none"],
      hairPoolM: ["hair_m_short"],
      hairPoolF: ["hair_f_ponytail", "hair_f_bun"],
      symbol: "occ-mechanic",
    },
    electric_comms: {
      body: "body_workwear",
      headgear: "head_headset",
      tool: "tool_electric",
      beardPool: ["beard_none", "beard_stubble"],
      hairPoolM: ["hair_m_parted", "hair_m_short"],
      hairPoolF: ["hair_f_bob", "hair_f_ponytail"],
      symbol: "occ-mechanic",
    },
    medical: {
      body: "body_labcoat",
      headgear: "head_medical",
      tool: "tool_medical",
      beardPool: ["beard_none", "beard_goatee"],
      hairPoolM: ["hair_m_parted", "hair_m_short"],
      hairPoolF: ["hair_f_bun", "hair_f_bob"],
      symbol: "occ-nurse",
    },
    apothecary: {
      body: "body_labcoat",
      headgear: "head_glasses",
      tool: "tool_medical",
      beardPool: ["beard_goatee", "beard_none", "beard_mustache"],
      hairPoolM: ["hair_m_parted", "hair_m_wavy"],
      hairPoolF: ["hair_f_bun", "hair_f_long"],
      symbol: "occ-nurse",
    },
    science_lab: {
      body: "body_labcoat",
      headgear: "head_goggles",
      tool: "tool_science",
      beardPool: ["beard_none", "beard_goatee"],
      hairPoolM: ["hair_m_wavy", "hair_m_parted"],
      hairPoolF: ["hair_f_bun", "hair_f_ponytail"],
      symbol: "occ-teacher",
    },
    science_obs: {
      body: "body_scholar",
      headgear: "head_glasses",
      tool: "tool_science",
      beardPool: ["beard_goatee", "beard_mustache", "beard_none"],
      hairPoolM: ["hair_m_wavy", "hair_m_parted"],
      hairPoolF: ["hair_f_bun", "hair_f_bob"],
      symbol: "occ-teacher",
    },
    nature: {
      body: "body_apron",
      headgear: "head_none",
      tool: "tool_nature",
      beardPool: ["beard_none", "beard_full", "beard_stubble"],
      hairPoolM: ["hair_m_wavy", "hair_m_short"],
      hairPoolF: ["hair_f_ponytail", "hair_f_long", "hair_f_bun"],
      symbol: "occ-florist",
    },
    scholar: {
      body: "body_scholar",
      headgear: "head_glasses",
      tool: "tool_book_pen",
      beardPool: ["beard_none", "beard_goatee", "beard_mustache"],
      hairPoolM: ["hair_m_parted", "hair_m_wavy"],
      hairPoolF: ["hair_f_bun", "hair_f_bob"],
      symbol: "occ-teacher",
    },
    writer: {
      body: "body_scholar",
      headgear: "head_none",
      tool: "tool_book_pen",
      beardPool: ["beard_goatee", "beard_none", "beard_mustache"],
      hairPoolM: ["hair_m_wavy", "hair_m_parted"],
      hairPoolF: ["hair_f_long", "hair_f_bob"],
      symbol: "occ-writer",
    },
    finance: {
      body: "body_suit",
      headgear: "head_glasses",
      tool: "tool_finance",
      beardPool: ["beard_none", "beard_mustache"],
      hairPoolM: ["hair_m_slick", "hair_m_parted"],
      hairPoolF: ["hair_f_bob", "hair_f_bun"],
      symbol: "occ-banker",
    },
    precision: {
      body: "body_artisan",
      headgear: "head_glasses",
      tool: "tool_precision",
      beardPool: ["beard_mustache", "beard_goatee", "beard_none"],
      hairPoolM: ["hair_m_parted", "hair_m_slick"],
      hairPoolF: ["hair_f_bun", "hair_f_bob"],
      symbol: "occ-tailor",
    },
    textile: {
      body: "body_artisan",
      headgear: "head_none",
      tool: "tool_textile",
      beardPool: ["beard_none", "beard_mustache"],
      hairPoolM: ["hair_m_parted", "hair_m_wavy"],
      hairPoolF: ["hair_f_bun", "hair_f_long", "hair_f_bob"],
      symbol: "occ-tailor",
    },
    art_fine: {
      body: "body_artisan",
      headgear: "head_beret",
      tool: "tool_art_draft",
      beardPool: ["beard_goatee", "beard_mustache", "beard_none"],
      hairPoolM: ["hair_m_wavy", "hair_m_parted"],
      hairPoolF: ["hair_f_long", "hair_f_bob"],
      symbol: "occ-artist",
    },
    drafting: {
      body: "body_scholar",
      headgear: "head_glasses",
      tool: "tool_art_draft",
      beardPool: ["beard_none", "beard_goatee"],
      hairPoolM: ["hair_m_parted", "hair_m_short"],
      hairPoolF: ["hair_f_bob", "hair_f_ponytail"],
      symbol: "occ-artist",
    },
    craft: {
      body: "body_apron",
      headgear: "head_goggles",
      tool: "tool_craft",
      beardPool: ["beard_full", "beard_stubble", "beard_mustache", "beard_none"],
      hairPoolM: ["hair_m_short", "hair_m_wavy"],
      hairPoolF: ["hair_f_ponytail", "hair_f_bun"],
      symbol: "occ-mechanic",
    },
    stage_vocal: {
      body: "body_stage",
      headgear: "head_none",
      tool: "tool_music_voice",
      beardPool: ["beard_none", "beard_mustache", "beard_goatee"],
      hairPoolM: ["hair_m_slick", "hair_m_wavy"],
      hairPoolF: ["hair_f_long", "hair_f_bun", "hair_f_bob"],
      symbol: "occ-singer",
    },
    stage_inst: {
      body: "body_stage",
      headgear: "head_none",
      tool: "tool_instrument",
      beardPool: ["beard_none", "beard_goatee"],
      hairPoolM: ["hair_m_wavy", "hair_m_parted"],
      hairPoolF: ["hair_f_long", "hair_f_bun"],
      symbol: "occ-singer",
    },
  };

  // Explicit rules for all 132 professions in the puzzle suite
  const PROFESSION_TO_ARCHETYPE = {
    accompanist: { base: "stage_inst" },
    agent: { base: "detective", headgear: "head_none" },
    analyst: { base: "scholar" },
    apothecary: { base: "apothecary" },
    appraiser: { base: "precision" },
    arborist: { base: "nature" },
    archivist: { base: "scholar" },
    astronomer: { base: "science_obs" },
    auditor: { base: "finance" },
    baker: { base: "culinary" },
    banker: { base: "finance", headgear: "head_none" },
    baritone: { base: "stage_vocal", forceGender: "male" },
    beekeeper: { base: "nature", headgear: "head_goggles" },
    bellringer: { base: "custodian", tool: "tool_craft" },
    biologist: { base: "science_lab" },
    botanist: { base: "nature", body: "body_labcoat", headgear: "head_glasses" },
    brakeman: { base: "mechanic", body: "body_uniform" },
    broker: { base: "finance", headgear: "head_none" },
    calligrapher: { base: "art_fine", headgear: "head_none" },
    captain: { base: "navigation" },
    caretaker: { base: "custodian" },
    cartographer: { base: "drafting" },
    chemist: { base: "science_lab" },
    clerk: { base: "finance" },
    clockmaker: { base: "precision" },
    conductor: { base: "stage_vocal" },
    cook: { base: "culinary" },
    curator: { base: "scholar", body: "body_suit" },
    dendrologist: { base: "science_obs", tool: "tool_nature" },
    designer: { base: "art_fine" },
    director: { base: "stage_vocal", body: "body_suit" },
    dispatcher: { base: "electric_comms", body: "body_uniform" },
    diver: { base: "maritime" },
    doctor: { base: "medical" },
    draftsman: { base: "drafting" },
    driver: { base: "navigation" },
    dyer: { base: "textile", body: "body_apron" },
    ecologist: { base: "science_obs", tool: "tool_nature" },
    electrician: { base: "electric_comms", headgear: "head_hardhat" },
    embroiderer: { base: "textile" },
    engineer: { base: "mechanic" },
    engraver: { base: "precision" },
    farmer: { base: "nature" },
    fireman: { base: "mechanic" },
    fisher: { base: "maritime", headgear: "head_uniform_cap" },
    fishmonger: { base: "food_trade" },
    florist: { base: "nature" },
    flutist: { base: "stage_inst" },
    forecaster: { base: "science_obs" },
    foreman: { base: "mechanic" },
    gaffer: { base: "electric_comms", headgear: "head_hardhat" },
    gardener: { base: "nature" },
    geodesist: { base: "science_obs" },
    geologist: { base: "science_lab", headgear: "head_hardhat" },
    glassblower: { base: "craft" },
    goldsmith: { base: "precision" },
    guard: { base: "security" },
    harpist: { base: "stage_inst" },
    helmsman: { base: "navigation" },
    herbalist: { base: "apothecary", tool: "tool_nature" },
    historian: { base: "scholar" },
    horologist: { base: "precision" },
    hostler: { base: "mechanic", tool: "tool_electric" },
    hydrologist: { base: "science_obs" },
    illustrator: { base: "art_fine" },
    impresario: { base: "stage_vocal", body: "body_suit" },
    inkmaker: { base: "craft", headgear: "head_none" },
    inspector: { base: "detective" },
    instrumentalist: { base: "stage_inst" },
    janitor: { base: "custodian" },
    jeweler: { base: "precision" },
    journalist: { base: "writer" },
    keeper: { base: "security" },
    kinematician: { base: "science_obs" },
    kitemaker: { base: "craft", headgear: "head_none" },
    landscaper: { base: "nature" },
    lanternist: { base: "craft", headgear: "head_none" },
    lensmaker: { base: "precision" },
    librarian: { base: "scholar" },
    librettist: { base: "writer" },
    lineman: { base: "electric_comms", headgear: "head_hardhat" },
    loader: { base: "mechanic" },
    logician: { base: "scholar" },
    machinist: { base: "machinist" },
    mathematician: { base: "scholar" },
    mechanic: { base: "mechanic" },
    merchant: { base: "finance", headgear: "head_none" },
    mezzo: { base: "stage_vocal", forceGender: "female" },
    mycologist: { base: "science_lab", tool: "tool_nature" },
    narrator: { base: "writer", body: "body_stage" },
    naturalist: { base: "nature", headgear: "head_glasses" },
    navigator: { base: "navigation" },
    noodlemaker: { base: "culinary" },
    nurse: { base: "medical" },
    oboist: { base: "stage_inst" },
    oilpresser: { base: "food_trade" },
    operator: { base: "electric_comms" },
    optician: { base: "medical", headgear: "head_glasses" },
    orchardist: { base: "nature" },
    painter: { base: "art_fine" },
    physicist: { base: "science_obs" },
    pianist: { base: "stage_inst" },
    pilot: { base: "navigation" },
    planter: { base: "nature" },
    porter: { base: "security", tool: "tool_finance" },
    potter: { base: "craft", headgear: "head_none" },
    quartermaster: { base: "security", tool: "tool_finance" },
    quilter: { base: "textile" },
    repairman: { base: "mechanic" },
    researcher: { base: "science_lab" },
    ropemaker: { base: "textile", body: "body_workwear" },
    seedkeeper: { base: "nature" },
    signalman: { base: "electric_comms", body: "body_uniform" },
    silversmith: { base: "precision" },
    singer: { base: "stage_vocal" },
    soprano: { base: "stage_vocal", forceGender: "female" },
    switchman: { base: "mechanic", body: "body_uniform" },
    tailor: { base: "textile" },
    teacher: { base: "scholar" },
    telegrapher: { base: "electric_comms" },
    tenor: { base: "stage_vocal", forceGender: "male" },
    ticketmaster: { base: "finance", body: "body_uniform", headgear: "head_uniform_cap" },
    tinsmith: { base: "craft" },
    upholsterer: { base: "textile" },
    usher: { base: "security", headgear: "head_none" },
    vintner: { base: "food_trade", body: "body_artisan" },
    watchman: { base: "security" },
    weaver: { base: "textile" },
    woodcarver: { base: "craft", headgear: "head_none" },
    writer: { base: "writer" },
    yardmaster: { base: "mechanic", body: "body_uniform", headgear: "head_uniform_cap" },
    zitherist: { base: "stage_inst" },
  };

  // Vietnamese given-name gender lookup for natural face selection across all puzzles
  const FEMALE_NAMES = new Set([
    "ánh", "cẩm", "chi", "cúc", "giao", "hà", "hân", "hạnh", "hiền", "hương",
    "lan", "liên", "linh", "mai", "my", "mỹ", "nga", "ngọc", "oanh", "phương",
    "quyên", "thảo", "trang", "uyên", "yến",
  ]);
  const MALE_NAMES = new Set([
    "ân", "bách", "bảo", "biên", "bình", "đan", "đạt", "đức", "dũng", "dương",
    "duy", "hải", "hào", "hoàng", "hưng", "khang", "khoa", "kiên", "lâm", "lộc",
    "minh", "nam", "nhân", "phong", "phúc", "quân", "quốc", "sang", "sĩ", "sơn",
    "tuấn", "tùng", "vinh",
  ]);

  function hashString(text) {
    let h = 2166136261 >>> 0;
    const str = String(text || "");
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h >>> 0;
  }

  function resolveProfessionRule(occupation) {
    const key = String(occupation || "").trim().toLowerCase();
    const entry = PROFESSION_TO_ARCHETYPE[key] || { base: "scholar" };
    const base = ARCHETYPES[entry.base] || ARCHETYPES.scholar;
    return {
      occupationKey: key,
      body: entry.body || base.body,
      headgear: entry.headgear || base.headgear,
      tool: entry.tool || base.tool,
      beardPool: entry.beardPool || base.beardPool,
      hairPoolM: entry.hairPoolM || base.hairPoolM,
      hairPoolF: entry.hairPoolF || base.hairPoolF,
      forceGender: entry.forceGender || null,
      symbol: entry.symbol || base.symbol || "occ-default",
    };
  }

  function inferGender(name, rule, seed) {
    if (rule.forceGender === "male" || rule.forceGender === "female") {
      return rule.forceGender;
    }
    const cleanName = String(name || "").trim().toLowerCase();
    if (FEMALE_NAMES.has(cleanName)) {
      return "female";
    }
    if (MALE_NAMES.has(cleanName)) {
      return "male";
    }
    return seed % 2 === 0 ? "male" : "female";
  }

  /**
   * Generate a deterministic 6-layer character specification from `{ cell, name, occupation }`.
   */
  function generateCharacterSpec(character) {
    const cell = String((character && character.cell) || "A1");
    const name = String((character && character.name) || "");
    const occupation = String((character && character.occupation) || "");
    const rule = resolveProfessionRule(occupation);
    const seed = hashString(`${name}:${occupation}:${cell}`);

    const gender = inferGender(name, rule, seed);
    const face = gender === "female" ? "face_female" : "face_male";
    const hairPool = gender === "female" ? rule.hairPoolF : rule.hairPoolM;
    const hair = hairPool[seed % hairPool.length];

    // Rule: Female faces never receive a beard; male faces pick from the profession's beardPool
    const beard =
      gender === "female"
        ? "beard_none"
        : rule.beardPool[(seed >>> 3) % rule.beardPool.length];

    return {
      gender,
      body: rule.body,
      face,
      beard,
      hair,
      headgear: rule.headgear,
      tool: rule.tool,
      symbol: rule.symbol,
    };
  }

  function resolveSymbolId(occupation) {
    return resolveProfessionRule(occupation).symbol;
  }

  // ----------------------------------------------------------------- Built-in Layered Vector SVG Renderer

  const SVG_NS = "http://www.w3.org/2000/svg";

  function svgEl(tag, attrs = {}) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      el.setAttribute(k, String(v));
    }
    return el;
  }

  function drawBodyLayer(g, bodyId) {
    switch (bodyId) {
      case "body_suit":
        g.append(
          svgEl("path", { d: "M10 62 C10 46 20 41 32 41 C44 41 54 46 54 62 Z", fill: "#282320", stroke: "currentColor", "stroke-width": "1.8" }),
          svgEl("polygon", { points: "27,41 32,53 37,41", fill: "#ebe3d5" }),
          svgEl("polygon", { points: "31,44 32,56 33,44", fill: "#c24135" })
        );
        break;
      case "body_labcoat":
        g.append(
          svgEl("path", { d: "M10 62 C10 46 20 41 32 41 C44 41 54 46 54 62 Z", fill: "#ece8df", stroke: "currentColor", "stroke-width": "1.8" }),
          svgEl("path", { d: "M26 41 L32 54 L38 41", fill: "none", stroke: "#4a433d", "stroke-width": "1.5" })
        );
        break;
      case "body_uniform":
        g.append(
          svgEl("path", { d: "M10 62 C10 46 20 41 32 41 C44 41 54 46 54 62 Z", fill: "#1f2d3d", stroke: "currentColor", "stroke-width": "1.8" }),
          svgEl("line", { x1: "16", y1: "45", x2: "24", y2: "43", stroke: "#e6b35c", "stroke-width": "2" }),
          svgEl("line", { x1: "40", y1: "43", x2: "48", y2: "45", stroke: "#e6b35c", "stroke-width": "2" }),
          svgEl("circle", { cx: "32", cy: "49", r: "1.4", fill: "#e6b35c" }),
          svgEl("circle", { cx: "32", cy: "55", r: "1.4", fill: "#e6b35c" })
        );
        break;
      case "body_apron":
        g.append(
          svgEl("path", { d: "M10 62 C10 46 20 41 32 41 C44 41 54 46 54 62 Z", fill: "#5a3e2b", stroke: "currentColor", "stroke-width": "1.8" }),
          svgEl("path", { d: "M21 43 L43 43 L45 62 L19 62 Z", fill: "#ded4c1", stroke: "currentColor", "stroke-width": "1.4" })
        );
        break;
      case "body_workwear":
        g.append(
          svgEl("path", { d: "M10 62 C10 46 20 41 32 41 C44 41 54 46 54 62 Z", fill: "#46372b", stroke: "currentColor", "stroke-width": "1.8" }),
          svgEl("line", { x1: "23", y1: "42", x2: "23", y2: "62", stroke: "#e6b35c", "stroke-width": "2" }),
          svgEl("line", { x1: "41", y1: "42", x2: "41", y2: "62", stroke: "#e6b35c", "stroke-width": "2" })
        );
        break;
      case "body_artisan":
        g.append(
          svgEl("path", { d: "M10 62 C10 46 20 41 32 41 C44 41 54 46 54 62 Z", fill: "#4b2e26", stroke: "currentColor", "stroke-width": "1.8" }),
          svgEl("path", { d: "M26 41 L32 48 L38 41", fill: "none", stroke: "#e6b35c", "stroke-width": "1.6" })
        );
        break;
      case "body_stage":
        g.append(
          svgEl("path", { d: "M10 62 C10 46 20 41 32 41 C44 41 54 46 54 62 Z", fill: "#2b1924", stroke: "currentColor", "stroke-width": "1.8" }),
          svgEl("polygon", { points: "27,45 32,48 27,51", fill: "#e6b35c" }),
          svgEl("polygon", { points: "37,45 32,48 37,51", fill: "#e6b35c" })
        );
        break;
      case "body_scholar":
      default:
        g.append(
          svgEl("path", { d: "M10 62 C10 46 20 41 32 41 C44 41 54 46 54 62 Z", fill: "#3c2f25", stroke: "currentColor", "stroke-width": "1.8" }),
          svgEl("polygon", { points: "27,41 32,51 37,41", fill: "#dfd5c3" })
        );
        break;
    }
  }

  function drawFaceLayer(g, faceId) {
    // Neck
    g.appendChild(svgEl("rect", { x: "28", y: "35", width: "8", height: "8", rx: "2", fill: "#e6c7a8" }));
    if (faceId === "face_female") {
      g.append(
        svgEl("path", {
          d: "M21 22 C21 13 43 13 43 22 C43 31 37 38 32 38 C27 38 21 31 21 22 Z",
          fill: "#efd2b5",
          stroke: "#2b1d14",
          "stroke-width": "1.6",
        }),
        svgEl("circle", { cx: "27.5", cy: "24", r: "1.5", fill: "#231811" }),
        svgEl("circle", { cx: "36.5", cy: "24", r: "1.5", fill: "#231811" }),
        svgEl("path", { d: "M25.5 21.5 Q27.5 20.2 29.5 21.5", fill: "none", stroke: "#2b1d14", "stroke-width": "1.2" }),
        svgEl("path", { d: "M34.5 21.5 Q36.5 20.2 38.5 21.5", fill: "none", stroke: "#2b1d14", "stroke-width": "1.2" }),
        svgEl("path", { d: "M29 31.8 Q32 33.8 35 31.8", fill: "none", stroke: "#9e473c", "stroke-width": "1.6", "stroke-linecap": "round" })
      );
    } else {
      g.append(
        svgEl("path", {
          d: "M20 21 C20 12 44 12 44 21 L43 31 C42 36 37 38 32 38 C27 38 22 36 21 31 Z",
          fill: "#e5c29f",
          stroke: "#2b1d14",
          "stroke-width": "1.6",
        }),
        svgEl("circle", { cx: "27.5", cy: "24", r: "1.6", fill: "#231811" }),
        svgEl("circle", { cx: "36.5", cy: "24", r: "1.6", fill: "#231811" }),
        svgEl("line", { x1: "25", y1: "21", x2: "30", y2: "21.4", stroke: "#2b1d14", "stroke-width": "1.6", "stroke-linecap": "round" }),
        svgEl("line", { x1: "34", y1: "21.4", x2: "39", y2: "21", stroke: "#2b1d14", "stroke-width": "1.6", "stroke-linecap": "round" }),
        svgEl("path", { d: "M28.5 32 Q32 33 35.5 32", fill: "none", stroke: "#4a3022", "stroke-width": "1.5", "stroke-linecap": "round" })
      );
    }
  }

  function drawBeardLayer(g, beardId) {
    switch (beardId) {
      case "beard_mustache":
        g.appendChild(
          svgEl("path", {
            d: "M25.5 30.2 Q29 27.8 32 29.8 Q35 27.8 38.5 30.2 Q35 31.6 32 30.6 Q29 31.6 25.5 30.2 Z",
            fill: "#3a271c",
          })
        );
        break;
      case "beard_goatee":
        g.append(
          svgEl("path", { d: "M27 30 Q32 28.5 37 30", fill: "none", stroke: "#3a271c", "stroke-width": "1.8", "stroke-linecap": "round" }),
          svgEl("path", { d: "M29 34 L35 34 L33.5 39 L30.5 39 Z", fill: "#3a271c" })
        );
        break;
      case "beard_full":
        g.appendChild(
          svgEl("path", {
            d: "M21 27 C21 36 26 40 32 40 C38 40 43 36 43 27 L40 27 C39 32 36 33 32 33 C28 33 25 32 24 27 Z",
            fill: "#3a271c",
          })
        );
        break;
      case "beard_stubble":
        g.appendChild(
          svgEl("path", {
            d: "M22 29 C23 35 27 38 32 38 C37 38 41 35 42 29",
            fill: "none",
            stroke: "#4a362a",
            "stroke-width": "2.2",
            "stroke-dasharray": "1.2 2",
          })
        );
        break;
      default:
        break;
    }
  }

  function drawHairLayer(g, hairId) {
    const hairFill = "#2b1d14";
    switch (hairId) {
      case "hair_f_bun":
        g.append(
          svgEl("circle", { cx: "32", cy: "9.5", r: "5.2", fill: hairFill }),
          svgEl("path", { d: "M20 22 C20 12 44 12 44 22 C41 16 23 16 20 22 Z", fill: hairFill })
        );
        break;
      case "hair_f_long":
        g.append(
          svgEl("path", { d: "M18 22 C18 11 46 11 46 22 L46 39 L41 39 L41 21 C36 16 28 16 23 21 L23 39 L18 39 Z", fill: hairFill })
        );
        break;
      case "hair_f_ponytail":
        g.append(
          svgEl("path", { d: "M42 18 C48 18 50 25 47 32 C44 28 44 23 42 21 Z", fill: hairFill }),
          svgEl("path", { d: "M20 22 C20 12 44 12 44 22 C40 16 24 16 20 22 Z", fill: hairFill })
        );
        break;
      case "hair_f_bob":
        g.appendChild(
          svgEl("path", { d: "M19 23 C19 11 45 11 45 23 L45 33 L41 33 L41 21 C36 16 28 16 23 21 L23 33 L19 33 Z", fill: hairFill })
        );
        break;
      case "hair_m_slick":
        g.appendChild(
          svgEl("path", { d: "M20 20 C21 11 43 11 44 20 C39 15 25 15 20 20 Z", fill: hairFill })
        );
        break;
      case "hair_m_wavy":
        g.appendChild(
          svgEl("path", { d: "M19 22 C18 12 27 10 32 12 C38 10 46 12 45 22 C41 16 23 16 19 22 Z", fill: hairFill })
        );
        break;
      case "hair_m_short":
        g.appendChild(
          svgEl("path", { d: "M20 19 C21 12 43 12 44 19 C40 15 24 15 20 19 Z", fill: hairFill })
        );
        break;
      case "hair_m_parted":
      default:
        g.appendChild(
          svgEl("path", { d: "M20 21 C20 11 44 11 44 21 C39 16 30 15 25 18 C23 19 21 20 20 21 Z", fill: hairFill })
        );
        break;
    }
  }

  function drawHeadgearLayer(g, headgearId) {
    switch (headgearId) {
      case "head_chef_hat":
        g.append(
          svgEl("path", { d: "M20 15 C17 8 25 4 32 6 C39 4 47 8 44 15 Z", fill: "#f5f5f3", stroke: "#2b1d14", "stroke-width": "1.4" }),
          svgEl("rect", { x: "21", y: "14", width: "22", height: "4", fill: "#e5e4e0", stroke: "#2b1d14", "stroke-width": "1.2" })
        );
        break;
      case "head_uniform_cap":
        g.append(
          svgEl("path", { d: "M18 15 L46 15 L43 8 L21 8 Z", fill: "#1f2d3d", stroke: "#e6b35c", "stroke-width": "1.3" }),
          svgEl("path", { d: "M16 15 Q32 18 48 15", fill: "none", stroke: "#e6b35c", "stroke-width": "2.2" })
        );
        break;
      case "head_hardhat":
        g.append(
          svgEl("path", { d: "M19 16 C19 7 45 7 45 16 Z", fill: "#e6b35c", stroke: "#2b1d14", "stroke-width": "1.4" }),
          svgEl("line", { x1: "16", y1: "16", x2: "48", y2: "16", stroke: "#c4923c", "stroke-width": "2.4", "stroke-linecap": "round" })
        );
        break;
      case "head_beret":
        g.appendChild(
          svgEl("path", { d: "M18 16 C16 9 34 6 46 12 C44 15 34 16 18 16 Z", fill: "#8f241b", stroke: "#2b1d14", "stroke-width": "1.3" })
        );
        break;
      case "head_glasses":
        g.append(
          svgEl("circle", { cx: "27.5", cy: "24", r: "3.8", fill: "none", stroke: "#e6b35c", "stroke-width": "1.5" }),
          svgEl("circle", { cx: "36.5", cy: "24", r: "3.8", fill: "none", stroke: "#e6b35c", "stroke-width": "1.5" }),
          svgEl("line", { x1: "31.3", y1: "24", x2: "32.7", y2: "24", stroke: "#e6b35c", "stroke-width": "1.5" })
        );
        break;
      case "head_goggles":
        g.append(
          svgEl("rect", { x: "22.5", y: "20.5", width: "8", height: "6", rx: "2", fill: "rgba(127,179,204,0.35)", stroke: "#e6b35c", "stroke-width": "1.6" }),
          svgEl("rect", { x: "33.5", y: "20.5", width: "8", height: "6", rx: "2", fill: "rgba(127,179,204,0.35)", stroke: "#e6b35c", "stroke-width": "1.6" }),
          svgEl("line", { x1: "30.5", y1: "23.5", x2: "33.5", y2: "23.5", stroke: "#e6b35c", "stroke-width": "1.6" })
        );
        break;
      case "head_medical":
        g.append(
          svgEl("line", { x1: "20", y1: "15", x2: "44", y2: "15", stroke: "#ece8df", "stroke-width": "2.4" }),
          svgEl("circle", { cx: "32", cy: "15", r: "3.4", fill: "#7fb3cc", stroke: "#e6b35c", "stroke-width": "1.4" })
        );
        break;
      case "head_headset":
        g.append(
          svgEl("path", { d: "M19 25 C19 11 45 11 45 25", fill: "none", stroke: "#e6b35c", "stroke-width": "1.8" }),
          svgEl("circle", { cx: "19.5", cy: "25", r: "2.6", fill: "#e6b35c" }),
          svgEl("circle", { cx: "44.5", cy: "25", r: "2.6", fill: "#e6b35c" })
        );
        break;
      default:
        break;
    }
  }

  function drawToolBadgeLayer(g, symbolId) {
    // Sub-badge in the bottom-right corner showing the profession tool icon
    const badge = svgEl("g", { transform: "translate(42, 42)" });
    badge.append(
      svgEl("circle", { cx: "10", cy: "10", r: "9.5", fill: "#1b130e", stroke: "#e6b35c", "stroke-width": "1.4" })
    );
    const innerSvg = svgEl("svg", { x: "3", y: "3", width: "14", height: "14", viewBox: "0 0 24 24" });
    const use = svgEl("use", { href: `${SPRITE_URL}#${symbolId}` });
    innerSvg.appendChild(use);
    badge.appendChild(innerSvg);
    g.appendChild(badge);
  }

  function createLayeredSvgPortrait(spec) {
    const svg = svgEl("svg", {
      class: "card-avatar__svg",
      viewBox: "0 0 64 64",
      "aria-hidden": "true",
    });

    const faceG = svgEl("g", { "data-layer": "face", "data-id": spec.face, transform: "translate(0, -3)" });
    const bodyG = svgEl("g", { "data-layer": "body", "data-id": spec.body });
    const beardG = svgEl("g", { "data-layer": "beard", "data-id": spec.beard, transform: "translate(0, -3)" });
    const hairG = svgEl("g", { "data-layer": "hair", "data-id": spec.hair, transform: "translate(0, -3)" });
    const headgearG = svgEl("g", { "data-layer": "headgear", "data-id": spec.headgear, transform: "translate(0, -3)" });
    const toolG = svgEl("g", { "data-layer": "tool", "data-id": spec.tool });

    drawFaceLayer(faceG, spec.face);
    drawBodyLayer(bodyG, spec.body);
    drawBeardLayer(beardG, spec.beard);
    drawHairLayer(hairG, spec.hair);
    drawHeadgearLayer(headgearG, spec.headgear);
    drawToolBadgeLayer(toolG, spec.symbol);

    svg.append(faceG, bodyG, beardG, hairG, headgearG, toolG);
    return svg;
  }

  function createImageLayerPortrait(wrapper, spec, character) {
    const layers = [
      ["face", spec.face],
      ["body", spec.body],
      ["beard", spec.beard],
      ["hair", spec.hair],
      ["headgear", spec.headgear],
      ["tool", spec.tool],
    ];
    for (const [folder, id] of layers) {
      if (!id || id.endsWith("_none")) {
        continue;
      }
      const img = document.createElement("img");
      img.src = `${LAYER_BASE_URL}/${folder}/${id}${LAYER_EXT}`;
      img.alt = "";
      img.className = `card-avatar__layer card-avatar__layer--${folder}`;
      img.dataset.layer = folder;
      img.dataset.assetId = id;
      img.addEventListener("error", () => {
        wrapper.innerHTML = "";
        wrapper.appendChild(createLayeredSvgPortrait(spec));
      });
      wrapper.appendChild(img);
    }
    wrapper.title = `${character.name} — ${character.occupation}`;
    return wrapper;
  }

  function createAvatarElement(character) {
    const wrapper = document.createElement("div");
    wrapper.className = "card-avatar";

    const occKey = String((character && character.occupation) || "").trim().toLowerCase();
    const nameKey = String((character && character.name) || "").trim().toLowerCase();
    const customSrc = CUSTOM_PORTRAITS[nameKey] || CUSTOM_PORTRAITS[occKey];

    if (customSrc) {
      const img = document.createElement("img");
      img.src = customSrc;
      img.alt = `${character.name} (${character.occupation})`;
      img.className = "card-avatar__img";
      wrapper.appendChild(img);
      return wrapper;
    }

    const spec = generateCharacterSpec(character || {});
    wrapper.dataset.gender = spec.gender;
    wrapper.dataset.body = spec.body;
    wrapper.dataset.face = spec.face;
    wrapper.dataset.beard = spec.beard;
    wrapper.dataset.hair = spec.hair;
    wrapper.dataset.headgear = spec.headgear;
    wrapper.dataset.tool = spec.tool;

    if (USE_IMAGE_LAYERS) {
      return createImageLayerPortrait(wrapper, spec, character || {});
    }

    wrapper.appendChild(createLayeredSvgPortrait(spec));
    return wrapper;
  }

  global.GriductivePortraits = {
    SPRITE_URL,
    ASSET_CATALOG,
    ARCHETYPES,
    PROFESSION_TO_ARCHETYPE,
    createAvatarElement,
    generateCharacterSpec,
    resolveProfessionRule,
    resolveSymbolId,
  };
})(window);
