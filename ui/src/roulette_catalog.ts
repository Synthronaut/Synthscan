export type RouletteVibe = 'Squad' | 'Solo' | 'Brutal' | 'Payday' | 'Wildcard' | 'Endgame';

export interface RouletteCategoryDef {
  id: string;
  label: string;
  color: string;
  accent: string;
  tagline: string;
}

export interface RoulettePresetDef {
  id: string;
  label: string;
  hint: string;
  cats: string[] | 'all' | 'none';
}

export interface RouletteEntry {
  id: string;
  label: string;
  wheelLabel: string;
  catId: string;
  category: string;
  description: string;
  color: string;
  vibe: RouletteVibe;
  isBlueprint?: boolean;
  isShip?: boolean;
  isWanted?: boolean;
  blueprintIndex?: number;
  shipCrc?: number;
  shipName?: string;
  targetMaterial?: string;
  navKind?: string;
  navLabel?: string;
  navTarget?: string;
}

export const ROULETTE_CATEGORIES: RouletteCategoryDef[] = [
  { id: 'pvp', label: 'PvP', color: '#286c94', accent: '#62ccff', tagline: 'Hunting & piracy' },
  { id: 'masochism', label: 'Masochism', color: '#723474', accent: '#e288f0', tagline: 'Pure pain & grit' },
  { id: 'mining', label: 'Mining', color: '#2a7044', accent: '#6de39b', tagline: 'Beams & boulders' },
  { id: 'trading', label: 'Trading', color: '#8a661c', accent: '#f5be58', tagline: 'Hauling & salvage' },
  { id: 'missions', label: 'Missions', color: '#2c5c92', accent: '#7ab4ff', tagline: 'Contracts & raids' },
  { id: 'exploration', label: 'Exploration', color: '#2c686c', accent: '#64dfdf', tagline: 'Black sites & voids' },
  { id: 'social', label: 'Social', color: '#703a8a', accent: '#d294f7', tagline: 'Chaos with homies' },
  { id: 'racing', label: 'Racing', color: '#8c561a', accent: '#ff9d4d', tagline: 'Speed & skimming' },
  { id: 'chaos', label: 'Chaos', color: '#8c3036', accent: '#ff7b82', tagline: 'Unhinged stunts' },
  { id: 'collection', label: 'Collection', color: '#20806a', accent: '#56e3ba', tagline: 'Trophies & high Q' },
  { id: 'blueprints', label: 'Unlock BP', color: '#187c8e', accent: '#62ccff', tagline: 'Missing recipes' },
  { id: 'ships', label: 'Earn Ship', color: '#8a5c1e', accent: '#fbbf24', tagline: 'Unowned hulls' },
];

export const ROULETTE_PRESETS: RoulettePresetDef[] = [
  { id: 'all', label: 'All In', hint: 'Every category active', cats: 'all' },
  { id: 'discord', label: 'Discord Chaos', hint: 'PvP, Masochism, Chaos, Social & Racing', cats: ['pvp', 'masochism', 'chaos', 'social', 'racing'] },
  { id: 'grind', label: 'Grind Night', hint: 'Unlock BPs, Ships, Collection, Mining & Missions', cats: ['blueprints', 'ships', 'collection', 'mining', 'missions', 'trading'] },
  { id: 'pyro', label: 'Pyro Endgame', hint: 'PvP, Collection, Exploration, Missions & Ships', cats: ['pvp', 'collection', 'exploration', 'missions', 'ships'] },
  { id: 'zth', label: 'Zero-to-Hero', hint: 'Masochism, Missions, Collection & Social', cats: ['masochism', 'missions', 'collection', 'social', 'chaos'] },
  { id: 'none', label: 'Clear All', hint: 'Disable all', cats: 'none' },
];

export const STATIC_FATES: RouletteEntry[] = [
  // ================= PvP (12) =================
  {
    id: 'pvp-1', label: 'BOUNTY HUNT', wheelLabel: 'BOUNTY HUNT', catId: 'pvp', category: 'PvP',
    description: 'Grab a player bounty contract and hunt down a named fugitive across the shard. No mercy.',
    color: '#205c80', vibe: 'Solo', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-2', label: 'OPEN SEASON', wheelLabel: 'OPEN SEASON', catId: 'pvp', category: 'PvP',
    description: 'Drop into an active PvP hotspot (GrimHEX / Yela / Shepherd\'s Rest) and pick an honest dogfight.',
    color: '#1c4870', vibe: 'Brutal', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-3', label: 'HULL SCRAPER', wheelLabel: 'HULL SCRAPER', catId: 'pvp', category: 'PvP',
    description: 'Soft-kill or ram-board an enemy combatant, swap seats or loot their weapons cleanly.',
    color: '#702a2c', vibe: 'Wildcard', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-4', label: 'GRIMHEX FIGHT CLUB', wheelLabel: 'FIGHT CLUB', catId: 'pvp', category: 'PvP',
    description: 'Challenge someone at GrimHEX to a bare-knuckle brawl or 1v1 pad duel behind closed doors.',
    color: '#226284', vibe: 'Squad', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-5', label: 'WANTED: CRIMESTAT 5', wheelLabel: 'CS5 SPEEDRUN', catId: 'pvp', category: 'PvP',
    description: 'Speedrun to Crimestat 5 without touching a friendly citizen, then hold out against bounty hunters for 15 minutes.',
    color: '#762c2e', vibe: 'Brutal', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-6', label: 'PIRACY INTERDICT', wheelLabel: 'PIRACY RUN', catId: 'pvp', category: 'PvP',
    description: 'Set up a Mantis/dampener ambush along a hot trade lane, hail a hauler, and negotiate toll or cargo cleanly.',
    color: '#582a70', vibe: 'Squad', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-7', label: 'RENTAL MURDER DERBY', wheelLabel: 'RENTAL DERBY', catId: 'pvp', category: 'PvP',
    description: 'The whole Discord squad rents cheap starters or snubs. Last ship still flying over Daymar wins the pot.',
    color: '#6c282c', vibe: 'Squad', navKind: 'ship_finder', navLabel: 'Ship Finder →',
  },
  {
    id: 'pvp-8', label: 'TORPEDO THERAPY', wheelLabel: 'TORPEDO', catId: 'pvp', category: 'PvP',
    description: 'Pull an Eclipse, Retaliator, or stealth bomber and delete a high-value hostile ship with a single torpedo salvo.',
    color: '#1e4a74', vibe: 'Payday', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-9', label: 'GHOST ARENA CHAMPION', wheelLabel: 'GHOST ARENA', catId: 'pvp', category: 'PvP',
    description: 'Push into Ruin Station\'s Ghost Arena Contested Zone in Pyro and survive 2 keycard/chest cycles.',
    color: '#2a5e8c', vibe: 'Endgame', navKind: 'executive_hangar', navLabel: 'Exec Hangar →',
  },
  {
    id: 'pvp-10', label: 'PYRO GATEKEEPER', wheelLabel: 'GATEKEEPER', catId: 'pvp', category: 'PvP',
    description: 'Patrol outside Pyro Gateway or Bloom\'s orbits, scan arriving traffic, and win a multi-ship skirmish.',
    color: '#254f7a', vibe: 'Squad', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-11', label: 'CAPITAL BOARDING', wheelLabel: 'BOARDING OPS', catId: 'pvp', category: 'PvP',
    description: 'EVA onto an active enemy Polaris, 890J, or Hammerhead, breach the collar, and contest the bridge.',
    color: '#63294d', vibe: 'Endgame', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'pvp-12', label: 'CZ VAULT LOCKDOWN', wheelLabel: 'VAULT BREACH', catId: 'pvp', category: 'PvP',
    description: 'Contest the Supervisor red-door room in Checkmate or Orbituary solo or duo and hold the room for 5 minutes.',
    color: '#1f5578', vibe: 'Endgame', navKind: 'executive_hangar', navLabel: 'Exec Hangar →',
  },

  // ================= Masochism (16) =================
  {
    id: 'mas-1', label: 'YEET FROM ORBIT', wheelLabel: 'ORBIT YEET', catId: 'masochism', category: 'Masochism',
    description: 'Strip down or pack minimal suit thrust, bail out at upper atmosphere above Hurston, and find a way to survive.',
    color: '#4c2454', vibe: 'Brutal',
  },
  {
    id: 'mas-2', label: 'FREEFALL YOLO', wheelLabel: 'FREEFALL', catId: 'masochism', category: 'Masochism',
    description: 'Climb to the tallest jagged spire on any moon, cut EVA thrusters, and surf down the cliff face alive.',
    color: '#54265c', vibe: 'Wildcard',
  },
  {
    id: 'mas-3', label: 'GLASS CANNON', wheelLabel: 'GLASS CANNON', catId: 'masochism', category: 'Masochism',
    description: 'Strip your ship shields off completely and clear a hostile combat bounty on pure dodging and throttle.',
    color: '#702a2e', vibe: 'Brutal',
  },
  {
    id: 'mas-4', label: 'DEATHWISH DIPLOMAT', wheelLabel: 'UNARMED ZONE', catId: 'masochism', category: 'Masochism',
    description: 'Enter an active contested site with zero firearms equipped—only a Medgun and Tractor Beam. Escape with loot.',
    color: '#482250', vibe: 'Brutal',
  },
  {
    id: 'mas-5', label: 'CATALYTIC BANKRUPTCY', wheelLabel: 'BAD TRADE', catId: 'masochism', category: 'Masochism',
    description: 'Run the single worst trade loop you can find—intentionally buy high, haul across a planet, and sell for a loss.',
    color: '#6a282e', vibe: 'Wildcard',
  },
  {
    id: 'mas-6', label: 'AURORA PAIN TRADER', wheelLabel: 'PAIN TRADER', catId: 'masochism', category: 'Masochism',
    description: 'Complete 6 consecutive hauling or box contracts using ONLY an Aurora MR or base starter Mustang. Zero swaps.',
    color: '#604a18', vibe: 'Brutal',
  },
  {
    id: 'mas-7', label: 'CRIMESTAT DETOX', wheelLabel: 'CS5 DETOX', catId: 'masochism', category: 'Masochism',
    description: 'Rack up Crimestat 5, land politely at Security Post Kareah or a comms array, turn yourself in, and mine rocks out.',
    color: '#6e2a2e', vibe: 'Brutal',
  },
  {
    id: 'mas-8', label: 'SUB-CRUISE THE HARD WAY', wheelLabel: 'NO QUANTUM', catId: 'masochism', category: 'Masochism',
    description: 'Accept an orbital/moon courier job and fly manually at max NAV/SCM boost without engaging Quantum Drive.',
    color: '#5c4616', vibe: 'Solo',
  },
  {
    id: 'mas-9', label: 'HOSPITAL GOWN BUNKER', wheelLabel: 'GOWN BUNKER', catId: 'masochism', category: 'Masochism',
    description: 'Wear ONLY the hospital gown + basic helmet. Enter a hostile bunker empty-handed and knock out a guard for gear.',
    color: '#732f58', vibe: 'Brutal',
  },
  {
    id: 'mas-10', label: 'IRON-MAN ZERO TO HERO', wheelLabel: 'ZERO TO HERO', catId: 'masochism', category: 'Masochism',
    description: 'Park all pledge ships, send spare aUEC to a friend for safekeeping, start naked at 0 aUEC, and hit 100k.',
    color: '#643269', vibe: 'Endgame',
  },
  {
    id: 'mas-11', label: 'KLESCHER GREAT ESCAPE', wheelLabel: 'PRISON BREAK', catId: 'masochism', category: 'Masochism',
    description: 'Get jailed with 2+ hours sentence, run the Klescher escape tunnels blind through the fan, escape to surface, clear CS.',
    color: '#5e2348', vibe: 'Brutal',
  },
  {
    id: 'mas-12', label: 'SNUB ACROSS PYRO', wheelLabel: 'SNUB IN PYRO', catId: 'masochism', category: 'Masochism',
    description: 'Survive a Pyro excursion flying a Fury, Merlin, or MPUV. Beg rides or hitch inside a friend\'s cargo hold to cross jumps.',
    color: '#763663', vibe: 'Squad',
  },
  {
    id: 'mas-13', label: 'NO HUD MK1 EYEBALL', wheelLabel: 'NO HUD PILOT', catId: 'masochism', category: 'Masochism',
    description: 'Take off your helmet or turn visor HUD off completely. Win a ship bounty reading ONLY physical cockpit MFDs.',
    color: '#582962', vibe: 'Brutal',
  },
  {
    id: 'mas-14', label: 'RADIATION TOURIST', wheelLabel: 'NO RAD SUIT', catId: 'masochism', category: 'Masochism',
    description: 'Walk into a Pyro storm / Lazarus hazard zone without a Sterling radiation suit. Race your medpen stack to extract loot.',
    color: '#7c2b3c', vibe: 'Brutal',
  },
  {
    id: 'mas-15', label: '1 HP HERO CHALLENGE', wheelLabel: 'T2 INJURY RUN', catId: 'masochism', category: 'Masochism',
    description: 'Keep an untreated Tier 2/3 limb injury active while clearing an entire hostile combat bunker before touching a medbed.',
    color: '#612553', vibe: 'Brutal',
  },
  {
    id: 'mas-16', label: 'SIDEARM ONLY NIGHTFALL', wheelLabel: 'PISTOL ONLY', catId: 'masochism', category: 'Masochism',
    description: 'Carry nothing heavier than an Arclight or Coda pistol with 4 mags into a hostile Pyro outpost or Distro Center.',
    color: '#6e2d48', vibe: 'Solo',
  },

  // ================= Mining (11) =================
  {
    id: 'min-1', label: 'QUANTANIUM MANIAC', wheelLabel: '32 SCU QUANT', catId: 'mining', category: 'Mining',
    description: 'Extract 32+ SCU of high-purity Quantainium solo and make the refinery dock before stability blows.',
    color: '#245e36', vibe: 'Payday', navKind: 'planner_ore', navLabel: 'Mining Tools →', navTarget: 'Quantainium',
  },
  {
    id: 'min-2', label: 'DETONATION SURFER', wheelLabel: 'QUANT BOOM', catId: 'mining', category: 'Mining',
    description: 'Intentionally red-zone a tiny rock until catastrophic overcharge—see how close your hull survives the blast.',
    color: '#28663a', vibe: 'Wildcard', navKind: 'planner', navLabel: 'Mining Tools →',
  },
  {
    id: 'min-3', label: 'VOLATILE BELT ROULETTE', wheelLabel: 'VOLATILE ROCK', catId: 'mining', category: 'Mining',
    description: 'Hunt the Aaron Halo or Pyro clusters for the highest-instability boulder you can crack without popping your head.',
    color: '#225834', vibe: 'Solo', navKind: 'planner', navLabel: 'Mining Tools →',
  },
  {
    id: 'min-4', label: 'CLAIM JUMP DEFENDER', wheelLabel: 'CLAIM FLAG', catId: 'mining', category: 'Mining',
    description: 'Drop onto a hot moon surface ridge, defend your multi-rock mining cluster with turrets armed until full.',
    color: '#2a683c', vibe: 'Squad', navKind: 'planner', navLabel: 'Mining Tools →',
  },
  {
    id: 'min-5', label: 'CAVE HAND-MINER GRIND', wheelLabel: 'HAND MINE', catId: 'mining', category: 'Mining',
    description: 'Zero ships after landing: hike deep into a cave with only your Pyro RYT Multi-Tool and fill a full backpack of gems.',
    color: '#244c4c', vibe: 'Solo', navKind: 'planner_ore', navLabel: 'Mining Tools →', navTarget: 'Janalite',
  },
  {
    id: 'min-6', label: 'HATHOR SURFACE OPS', wheelLabel: 'HATHOR ORE', catId: 'mining', category: 'Mining',
    description: 'Fly into an active Hathor Align & Mine site in Stanton and extract fresh crater deposits in a Prospector or GEO.',
    color: '#286b4a', vibe: 'Endgame', navKind: 'planner_ore', navLabel: 'Mining Tools →', navTarget: 'Carinite',
  },
  {
    id: 'min-7', label: 'MOLE SQUAD OVERDRIVE', wheelLabel: 'MOLE CREW', catId: 'mining', category: 'Mining',
    description: 'Put homies in 2+ MOLE mining turrets on Discord and double-beam an 80,000+ mass tier boulder cleanly.',
    color: '#1f5731', vibe: 'Squad', navKind: 'planner', navLabel: 'Mining Tools →',
  },
  {
    id: 'min-8', label: 'CARINITE ATLS GEO RUN', wheelLabel: 'ATLS GEO', catId: 'mining', category: 'Mining',
    description: 'Pack an ATLS GEO mech into your cargo ramp, drop onto Aberdeen/Monox, and extract pure Carinite.',
    color: '#2b6e42', vibe: 'Payday', navKind: 'planner_ore', navLabel: 'Mining Tools →', navTarget: 'Carinite',
  },
  {
    id: 'min-9', label: 'ZERO-GADGET FEATHERWEIGHT', wheelLabel: 'NO MODULES', catId: 'mining', category: 'Mining',
    description: 'Crack a tough tier rock using raw throttle distance and mousewheel feathering—zero consumables or passive modules.',
    color: '#255238', vibe: 'Brutal', navKind: 'planner', navLabel: 'Mining Tools →',
  },
  {
    id: 'min-10', label: 'STILERON / RICCITE HUNT', wheelLabel: 'PYRO GEMS', catId: 'mining', category: 'Mining',
    description: 'Cross into Pyro\'s hot moons (Ignis / Pyro V / Terminus) and haul home refined Stileron or Riccite.',
    color: '#26614d', vibe: 'Payday', navKind: 'planner_ore', navLabel: 'Mining Tools →', navTarget: 'Stileron',
  },
  {
    id: 'min-11', label: 'BOOKMARK RETURN CHALLENGE', wheelLabel: 'BOOKMARK RUN', catId: 'mining', category: 'Mining',
    description: 'Drop a Rock Bookmark on an untouched cluster, jump across the system, and fly back using only SynthScan bearings.',
    color: '#21593f', vibe: 'Solo', navKind: 'bookmarks', navLabel: 'Rock Bookmarks →',
  },

  // ================= Trading & Salvage (11) =================
  {
    id: 'trd-1', label: 'MAX SCU HIGH-STAKES', wheelLabel: 'MAX HAUL', catId: 'trading', category: 'Trading',
    description: 'Invest 75%+ of your liquid wallet into filling a C2, Caterpillar, or Hull C on a real profit route.',
    color: '#624c16', vibe: 'Payday', navKind: 'buyer_alerts', navLabel: 'Buyer Alerts →',
  },
  {
    id: 'trd-2', label: 'TERMINAL ROULETTE BUY', wheelLabel: 'BLIND TRADE', catId: 'trading', category: 'Trading',
    description: 'Buy the very first cargo commodity shown at an outpost kiosk without checking price websites first.',
    color: '#6a5218', vibe: 'Wildcard', navKind: 'item_finder', navLabel: 'Item Finder →',
  },
  {
    id: 'trd-3', label: 'CONTRABAND SMUGGLER', wheelLabel: 'SMUGGLER', catId: 'trading', category: 'Trading',
    description: 'Buy Maze, SLAM, or Neon at a sketchy lab and offload it cleanly at Brio\'s Breaker Yard or GrimHEX.',
    color: '#5c2a72', vibe: 'Brutal', navKind: 'item_finder', navLabel: 'Item Finder →',
  },
  {
    id: 'trd-4', label: 'TINY HAULER HUSTLE', wheelLabel: 'MICRO HAUL', catId: 'trading', category: 'Trading',
    description: 'Make 100k+ profit exclusively running hauling or high-margin cargo inside ships under 20 SCU.',
    color: '#604a16', vibe: 'Solo', navKind: 'item_finder', navLabel: 'Item Finder →',
  },
  {
    id: 'trd-5', label: 'DERELICT SCRAP KING', wheelLabel: 'SCRAP KING', catId: 'trading', category: 'Trading',
    description: 'Pull a Vulture or Fortune, find a fallen warship wreck, and strip every hull plate and weapon off it.',
    color: '#264e50', vibe: 'Payday', navKind: 'item_finder', navLabel: 'Item Finder →',
  },
  {
    id: 'trd-6', label: 'OFF-GRID CARGO JENGA', wheelLabel: 'CARGO JENGA', catId: 'trading', category: 'Trading',
    description: 'Overstuff your cargo bay well past its snapped grid capacity—get the ramp closed and sell every loose box intact.',
    color: '#75581b', vibe: 'Wildcard', navKind: 'item_finder', navLabel: 'Item Finder →',
  },
  {
    id: 'trd-7', label: 'CAPITAL HULK MUNCHER', wheelLabel: 'CAPITAL SCRAP', catId: 'trading', category: 'Trading',
    description: 'Track down a dead Polaris, Reclaimer, or 890 Jump wreck and disintegrate / scrape until every hopper bursts.',
    color: '#2c5b5c', vibe: 'Squad', navKind: 'item_finder', navLabel: 'Item Finder →',
  },
  {
    id: 'trd-8', label: 'ATLS MECH DOCKSHIFT', wheelLabel: 'ATLS LOADER', catId: 'trading', category: 'Trading',
    description: 'Complete an entire hauling stack moving every single 8–32 SCU container exclusively inside an ATLS power-loader.',
    color: '#6c511d', vibe: 'Solo', navKind: 'ship_finder', navLabel: 'Ship Finder →', navTarget: 'ATLS',
  },
  {
    id: 'trd-9', label: 'HULL-C GATEWAY RUN', wheelLabel: 'HULL-C DOCK', catId: 'trading', category: 'Trading',
    description: 'Run a massive Hull-C external spindle load between orbital stations & jump gateways without grazing a ring.',
    color: '#735b20', vibe: 'Payday', navKind: 'ship_finder', navLabel: 'Ship Finder →', navTarget: 'Hull C',
  },
  {
    id: 'trd-10', label: 'SALVAGE ARMORY LOOTER', wheelLabel: 'COMPONENT JACK', catId: 'trading', category: 'Trading',
    description: 'Hunt abandoned player/NPC wrecks and strip stealth Grade A shields, weapons, or Attritions into your freight elevator.',
    color: '#325a4c', vibe: 'Payday', navKind: 'item_finder', navLabel: 'Item Finder →',
  },
  {
    id: 'trd-11', label: 'PYRO BARTER BROKER', wheelLabel: 'BARTER TRADER', catId: 'trading', category: 'Trading',
    description: 'Stock up tradeable scrip, pearls, or rare materials and make a real freight-elevator trade deal with Wikelo or players.',
    color: '#5e4b1e', vibe: 'Endgame', navKind: 'knick_knacks', navLabel: 'Knick-Knacks →',
  },

  // ================= Missions (12) =================
  {
    id: 'mis-1', label: 'HVT BLITZKRIEG', wheelLabel: 'HVT RUSH', catId: 'missions', category: 'Missions',
    description: 'Accept an ERT / VHRT high-value bounty target and splash the primary hull in under 8 minutes from accept.',
    color: '#205c80', vibe: 'Payday', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-2', label: 'STRANGER CARGO ESCORT', wheelLabel: 'ESCORT GUARD', catId: 'missions', category: 'Missions',
    description: 'Offer free turret/wingman escort to a real hauler in chat from orbit to sale terminal without firing a stray shot.',
    color: '#1e4a72', vibe: 'Squad', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-3', label: 'DISTRESS CENTER RAID', wheelLabel: 'DISTRO RAID', catId: 'missions', category: 'Missions',
    description: 'Clear an active Distribution Center combat contract solo through both surface wings and extract every chest.',
    color: '#702c2e', vibe: 'Solo', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-4', label: 'BLACKBOX CIPHER STEALTH', wheelLabel: 'CIPHER RUN', catId: 'missions', category: 'Missions',
    description: 'Complete an underground data-heist or blackbox recovery using suppressed SMGs/pistols—stay quiet as long as possible.',
    color: '#582a70', vibe: 'Solo', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-5', label: 'TRAUMA TEAM MEDEVAC', wheelLabel: 'MEDEVAC', catId: 'missions', category: 'Missions',
    description: 'Answer a real player\'s rescue beacon in global chat, land under fire, revive them, and extract to clinic.',
    color: '#265e38', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'mis-6', label: 'XENOTHREAT / 9-TAILS CHAIN', wheelLabel: 'MERC CHAIN X3', catId: 'missions', category: 'Missions',
    description: 'Chain three back-to-back bunker/mercenary contracts across MicroTech or Pyro without docking to re-arm once.',
    color: '#226082', vibe: 'Solo', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-7', label: '890 JUMP COUNTER-TERROR', wheelLabel: '890 BREACH', catId: 'missions', category: 'Missions',
    description: 'Accept the Boarding Action In Progress mission around MicroTech/ArcCorp and clear every luxury deck alive.',
    color: '#264e4e', vibe: 'Squad', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-8', label: 'ASD ONYX CLEARANCE', wheelLabel: 'ASD ONYX', catId: 'missions', category: 'Missions',
    description: 'Take an investigation contract into an ASD Onyx research complex and extract with data or an ASD Secure Drive.',
    color: '#215685', vibe: 'Endgame', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'ASD Secure Drive',
  },
  {
    id: 'mis-9', label: 'LAZARUS SPECIMEN EXTRACT', wheelLabel: 'LAZARUS LAB', catId: 'missions', category: 'Missions',
    description: 'Access an ASD Lazarus transport hub in Pyro I, brave the radiation zone, and extract bio-specimen loot alive.',
    color: '#2d627c', vibe: 'Endgame', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-10', label: 'PAF / OLP ALIGN & MINE', wheelLabel: 'OLP ALIGN', catId: 'missions', category: 'Missions',
    description: 'Squad up and clear a planetary PAF site + orbital OLP dish alignment loop to fire the Hathor orbital beam.',
    color: '#245873', vibe: 'Endgame', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-11', label: 'COMMS ARRAY BLACKOUT', wheelLabel: 'HACK COMMS', catId: 'missions', category: 'Missions',
    description: 'Infiltrate a hostile Comm Array silently with a Tigerclaw, wipe monitoring offline, and exfil before patrol arrives.',
    color: '#463878', vibe: 'Wildcard', navKind: 'mission_log', navLabel: 'Mission Log →',
  },
  {
    id: 'mis-12', label: 'RED SUPERVISOR CARD', wheelLabel: 'RED CARD', catId: 'missions', category: 'Missions',
    description: 'Fight through Checkmate or Ruin Station Contested Zone security and extract a fresh Red Supervisor keycard.',
    color: '#742d3e', vibe: 'Endgame', navKind: 'executive_hangar', navLabel: 'Exec Hangar →',
  },

  // ================= Exploration (14) =================
  {
    id: 'exp-1', label: 'BLIND QUANTUM DRIFT', wheelLabel: 'MOON DRIFT', catId: 'exploration', category: 'Exploration',
    description: 'Pick a random moon, drop out halfway through Quantum, descend wherever the nose points, and hike 3 km.',
    color: '#224c74', vibe: 'Solo', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-2', label: 'LAGRANGE DARK CAMP', wheelLabel: 'LAGRANGE', catId: 'exploration', category: 'Exploration',
    description: 'Drop dead-engine outside an unvisited Lagrange R&R cloud in Stanton or Pyro and see who stumbles past.',
    color: '#265252', vibe: 'Solo', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-3', label: 'NIGHT-SIDE NIGHTMARE', wheelLabel: 'NIGHT SURVEY', catId: 'exploration', category: 'Exploration',
    description: 'Use Day/Night Forecast to land cleanly on the pitch-black hemisphere of Hurston/Bloom and explore by flashlight.',
    color: '#4c2452', vibe: 'Solo', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-4', label: 'SATURN RING EVA WALK', wheelLabel: 'RING EVA', catId: 'exploration', category: 'Exploration',
    description: 'Nose right between two gigantic asteroids in Yela\'s ring or Pyro\'s belt and EVA spacewalk across the boulders.',
    color: '#224e76', vibe: 'Squad', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-5', label: 'BENNY HENGE PILGRIMAGE', wheelLabel: 'BENNY HENGE', catId: 'exploration', category: 'Exploration',
    description: 'Find the legendary hidden Benny\'s Noodle Shrine floating in Yela\'s asteroid belt using radial distances—no YouTube.',
    color: '#5a2a72', vibe: 'Solo', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-6', label: 'DEEP VOID SILENCE', wheelLabel: 'DEEP VOID', catId: 'exploration', category: 'Exploration',
    description: 'Cancel Quantum far outside planetary plane in Pyro, kill power completely, drift silently, and let Discord pick next move.',
    color: '#4a2450', vibe: 'Wildcard', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-7', label: 'JAVELIN WRECK SAFARI', wheelLabel: 'JAVELIN WRECK', catId: 'exploration', category: 'Exploration',
    description: 'Fly down to the crashed UEES Javelin destroyer hull on Daymar and walk the whole shattered superstructure on foot.',
    color: '#266169', vibe: 'Squad', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-8', label: 'STORM CHASER PYRO I', wheelLabel: 'PYRO STORM', catId: 'exploration', category: 'Exploration',
    description: 'Ride a hoverbike or Cyclone straight into Pyro I or Monox\'s violent electrical storm belts and survive 10 minutes.',
    color: '#285e70', vibe: 'Brutal', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-9', label: 'SPELUNKING ABYSS', wheelLabel: 'CAVE ABYSS', catId: 'exploration', category: 'Exploration',
    description: 'Drop flares down an uncharted sinkhole cave, repel into the deepest chamber on foot, and find your own way back up.',
    color: '#1f5458', vibe: 'Solo', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-10', label: 'GHOST ARENA TOURIST', wheelLabel: 'ARENA TOUR', catId: 'exploration', category: 'Exploration',
    description: 'Walk into Ruin Station\'s Contested Zone unarmed/low-profile just to see the Ghost Arena live with Discord watching.',
    color: '#2e5d73', vibe: 'Wildcard', navKind: 'executive_hangar', navLabel: 'Exec Hangar →',
  },
  {
    id: 'exp-11', label: 'MICROTECH GLACIER TREK', wheelLabel: 'ICE LAKE', catId: 'exploration', category: 'Exploration',
    description: 'Cross New Babbage\'s frozen lake at sunrise in a ground vehicle up to the northern pine peaks—screen-share postcard shot.',
    color: '#266970', vibe: 'Squad', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-12', label: 'WIKELO EMPORIUM VISIT', wheelLabel: 'WIKELO SHRINE', catId: 'exploration', category: 'Exploration',
    description: 'Make the pilgrimage to Dasi, Selo, or Kinga Station and tour every pedestal & display inside Banu collector Wikelo\'s museum.',
    color: '#256c63', vibe: 'Squad', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Wikelo',
  },
  {
    id: 'exp-13', label: 'RIVER BED RUNNER', wheelLabel: 'RIVER CANYON', catId: 'exploration', category: 'Exploration',
    description: 'Find one of microTech or Bloom\'s winding rivers from orbit, skim the waterline in a snub, and follow it to its delta.',
    color: '#24665c', vibe: 'Solo', navKind: 'daylight', navLabel: 'Day/Night →',
  },
  {
    id: 'exp-14', label: 'WHISTLER\'S CRYPT RAID', wheelLabel: 'DERELICT CRYPT', catId: 'exploration', category: 'Exploration',
    description: 'Track down Whistler\'s Crypt on Daymar or a Pyro derelict settlement and loot every hidden crate inside.',
    color: '#2d576e', vibe: 'Solo', navKind: 'daylight', navLabel: 'Day/Night →',
  },

  // ================= Social (14) =================
  {
    id: 'soc-1', label: 'INTERPLANETARY BAR CRAWL', wheelLabel: 'BAR CRAWL', catId: 'social', category: 'Social',
    description: 'Hit GrimHEX Old \'38, Lorville M&V, Area18 Wally\'s / G-Loc, and Orison Voyager in one continuous drunken run.',
    color: '#5c2c74', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-2', label: 'GLOBAL TAXI LORD', wheelLabel: 'TAXI LORD', catId: 'social', category: 'Social',
    description: 'Announce free Uber Spaceport rides in global chat for 20 minutes—no passenger left behind, even in Pyro.',
    color: '#266038', vibe: 'Social' as RouletteVibe, navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-3', label: 'DISCO MELEE TOURNAMENT', wheelLabel: 'MELEE PIT', catId: 'social', category: 'Social',
    description: 'Organize an 890J cargo bay or GrimHEX airlock bare-knuckle boxing bracket on Discord. Winner takes the pot.',
    color: '#722c2e', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-4', label: 'SLOW PARADE FORMATION', wheelLabel: 'CONVOY PARADE', catId: 'social', category: 'Social',
    description: 'Lead 3+ friends in single-file precision formation straight down Area18 skyline or New Babbage promenade.',
    color: '#2a6440', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-5', label: 'FRIENDLY RANSOM HEIST', wheelLabel: 'RANSOM RP', catId: 'social', category: 'Social',
    description: 'Trap a homie in a ship cargo hold or medbay over VOIP and demand 10,000 aUEC + an Ice Cream ransom from Discord.',
    color: '#5a2a70', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-6', label: 'NINJA STOWAWAY CREW', wheelLabel: 'STOWAWAY', catId: 'social', category: 'Social',
    description: 'Sneak aboard an open stranger\'s Hercules, Idris, or Polaris at a pad—see how long you can live on their ship undetected.',
    color: '#562e7c', vibe: 'Wildcard', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-7', label: 'DISCORD CHAT COMMANDER', wheelLabel: 'CHAT PICKS ALL', catId: 'social', category: 'Social',
    description: 'Share your screen in Discord: the voice channel picks your ship, weapon loadout, and next contract using only bad advice.',
    color: '#6b3287', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-8', label: 'MEDPEN RUSSIAN ROULETTE', wheelLabel: 'MEDGUN LOTTO', catId: 'social', category: 'Social',
    description: 'Squad stands in a circle cycling Hemozal / Opio / Demex shots until someone drops from overdrive. Medgun revives winner.',
    color: '#782f68', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-9', label: 'RANDOM DOOR GUNNER', wheelLabel: 'TURRET HIRE', catId: 'social', category: 'Social',
    description: 'Jump on a total stranger\'s turret in global chat and stay 100% loyal through whatever mayhem they fly you into.',
    color: '#4e3982', vibe: 'Wildcard', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-10', label: 'SPACEPORT UNION DOCKWORKER', wheelLabel: 'CARGO UNION', catId: 'social', category: 'Social',
    description: 'Camp a busy freight elevator in industrial yellow gear and "inspect" & tractor-help strangers load their crates.',
    color: '#623a78', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-11', label: 'PIRATE MOCK TRIAL', wheelLabel: 'SPACE COURT', catId: 'social', category: 'Social',
    description: 'Stop a ship or capture a homie, put them in the dock for "crimes against Stanton," and let Discord vote Guilty/Acquit.',
    color: '#742e5c', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-12', label: 'RANDOM MERGER SQUAD', wheelLabel: 'STRANGER SQUAD', catId: 'social', category: 'Social',
    description: 'Send party invites to 2 random Citizens via SynthScan Citizens tab and run a contract together without speaking.',
    color: '#5a368a', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-13', label: 'WIKELO CURATOR TOUR', wheelLabel: 'MUSEUM TOUR', catId: 'social', category: 'Social',
    description: 'Drag a friend or stranger through a Wikelo Emporium lecturing them in fake curator voice on every turn-in artifact.',
    color: '#4f3b7d', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },
  {
    id: 'soc-14', label: 'TRAUMA PLATINUM DISPATCH', wheelLabel: 'TRAUMA DISPATCH', catId: 'social', category: 'Social',
    description: 'Whole squad mounts a Pisces C8R / Apollo / Cutlass Red and roleplays hardcore radio dispatch for EVERY medical call in global.',
    color: '#34665c', vibe: 'Squad', navKind: 'people', navLabel: 'Citizens →',
  },

  // ================= Racing (10) =================
  {
    id: 'rac-1', label: 'ATMO PAD-TO-PAD SPRINT', wheelLabel: 'ATMO RACE', catId: 'racing', category: 'Racing',
    description: 'Race friends in-atmo from outpost pad to outpost pad with Quantum disabled. Full afterburner, minimum altitude.',
    color: '#6e4618', vibe: 'Squad', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'rac-2', label: 'DAYMAR CANYON SLASH', wheelLabel: 'CANYON RUN', catId: 'racing', category: 'Racing',
    description: 'Drop into Daymar\'s deepest desert canyons at max SCM—timer starts on drop, survives only if shields stay intact.',
    color: '#784c1a', vibe: 'Solo', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'rac-3', label: 'COFFEE-CAN SLOWPOKE CUP', wheelLabel: 'SLOWEST SHIP', catId: 'racing', category: 'Racing',
    description: 'Each friend pulls the slowest, chunkiest industrial brick they own (Reclaimer/Cutter/MPUV) for a zero-Q ring race.',
    color: '#644016', vibe: 'Squad', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'rac-4', label: 'LOW-FLY DECOUPLED SKIM', wheelLabel: 'LOW-FLY SKIM', catId: 'racing', category: 'Racing',
    description: 'Fly inverted or decoupled under 30m above Yela/Cellin ridges for 4 full minutes without grazing terrain.',
    color: '#744818', vibe: 'Brutal', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'rac-5', label: 'CYCLONE / STV RALLYCROSS', wheelLabel: 'STV RALLY', catId: 'racing', category: 'Racing',
    description: 'Load STVs or Cyclones in a Corsair/Hercules and race 5 km cross-country across moon boulders.',
    color: '#6a4416', vibe: 'Squad', navKind: 'ship_finder', navLabel: 'Ship Finder →',
  },
  {
    id: 'rac-6', label: 'GRIMHEX ASTEROID TRENCH', wheelLabel: 'GRIM TRENCH', catId: 'racing', category: 'Racing',
    description: 'Thread full boost right through the tightest floating rocks outside GrimHEX\'s hangars—clipping a rock disqualifies.',
    color: '#824d18', vibe: 'Brutal', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'rac-7', label: 'ATLS MECH MARATHON', wheelLabel: 'MECH RACE', catId: 'racing', category: 'Racing',
    description: 'Line up ATLS mechs on a moon flat and race 1.5 km stomping to an outpost bar. Last one buys rounds.',
    color: '#785020', vibe: 'Squad', navKind: 'ship_finder', navLabel: 'Ship Finder →', navTarget: 'ATLS',
  },
  {
    id: 'rac-8', label: 'ORISON CLOUD SLALOM', wheelLabel: 'ORISON SLALOM', catId: 'racing', category: 'Racing',
    description: 'Loop under and around Crusader\'s floating skybridges and Providence trusses at max boost cleanly.',
    color: '#6e4d22', vibe: 'Wildcard', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'rac-9', label: 'SNAKE VALLEY MIRROR DRIFT', wheelLabel: 'CANYON MIRROR', catId: 'racing', category: 'Racing',
    description: 'Pair up wing-to-wing through Clio or Hurston canyons—stay within 100m of your Discord lead at full speed.',
    color: '#7e481a', vibe: 'Squad', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },
  {
    id: 'rac-10', label: 'SPACEBRAKE DISABLED RUN', wheelLabel: 'NO BRAKE CUP', catId: 'racing', category: 'Racing',
    description: 'Complete an orbital station-dock speedrun without pressing Spacebrake (X) once. Decoupled retro-flip burns only.',
    color: '#724218', vibe: 'Brutal', navKind: 'hud_piracy', navLabel: 'Flight / Piracy →',
  },

  // ================= Chaos (12) =================
  {
    id: 'cha-1', label: 'MARKET CRASH DUMP', wheelLabel: 'MARKET DUMP', catId: 'chaos', category: 'Chaos',
    description: 'Buy 1,000 units of trash cargo and dump it at the worst-paying terminal just to watch the economy tick.',
    color: '#762a2c', vibe: 'Wildcard',
  },
  {
    id: 'cha-2', label: 'INSURANCE ART FORM', wheelLabel: 'INSURE IT', catId: 'chaos', category: 'Chaos',
    description: 'Launch your shiny ship, set cruise toward an asteroid, eject right before impact on Discord stream.',
    color: '#72282c', vibe: 'Wildcard',
  },
  {
    id: 'cha-3', label: 'CRUSHING GRAVITY OLYMPICS', wheelLabel: 'GRAVITY TEST', catId: 'chaos', category: 'Chaos',
    description: 'Land on a high-G body and see how long the crew can sprint and hurdle before everyone blacks out.',
    color: '#245c7e', vibe: 'Squad',
  },
  {
    id: 'cha-4', label: 'FAKE DISTRESS WELCOME', wheelLabel: 'FAKE DISTRESS', catId: 'chaos', category: 'Chaos',
    description: 'Set up an absurd dramatic RP rescue trap around an empty wreck and reward anyone bold enough to investigate.',
    color: '#70282c', vibe: 'Squad',
  },
  {
    id: 'cha-5', label: 'SPACE BUREAUCRAT RP', wheelLabel: 'BUREAUCRAT', catId: 'chaos', category: 'Chaos',
    description: 'Walk through Lorville/Area18 CBD in full business blazer inspecting random terminals like an angry UEE auditor.',
    color: '#285050', vibe: 'Wildcard',
  },
  {
    id: 'cha-6', label: 'DOUBLE OR NOTHING SPIN', wheelLabel: 'SPIN TWICE!', catId: 'chaos', category: 'Chaos',
    description: 'The wheel demands blood: SPIN TWICE RIGHT NOW and combine BOTH rolls into one cursed evening mission.',
    color: '#3a3a5e', vibe: 'Wildcard',
  },
  {
    id: 'cha-7', label: 'BLESSED FREE PASS', wheelLabel: 'FREE PASS', catId: 'chaos', category: 'Chaos',
    description: 'Mercy from the wheel! You or a homie gets one veto shield to skip ANY brutal punishment roll later.',
    color: '#266038', vibe: 'Payday',
  },
  {
    id: 'cha-8', label: 'AIRBORNE RAMP DROP POD', wheelLabel: 'HALO ROVER', catId: 'chaos', category: 'Chaos',
    description: 'Fly a Hercules/Corsair carrying a loaded Ursa or STV at 2,500m altitude, open the ramp, and drive out mid-air.',
    color: '#7c2b48', vibe: 'Squad',
  },
  {
    id: 'cha-9', label: 'SELF-DESTRUCT CHICKEN', wheelLabel: 'SD CHICKEN', catId: 'chaos', category: 'Chaos',
    description: 'Park an empty ship at a moon pad, trigger Self-Destruct, and race friends inside to loot the fridge before boom.',
    color: '#802830', vibe: 'Squad',
  },
  {
    id: 'cha-10', label: 'MYSTERY KEYBIND CURSE', wheelLabel: 'KEY SWAP', catId: 'chaos', category: 'Chaos',
    description: 'Let Discord swap Pitch & Yaw (or Invert Strafe Left/Right) for the next 15 minutes while streaming live.',
    color: '#692a54', vibe: 'Brutal',
  },
  {
    id: 'cha-11', label: 'GRAND THEFT CUTLASS', wheelLabel: 'GTA IN SPACE', catId: 'chaos', category: 'Chaos',
    description: 'Abandon your ship near a hostile bunker/outpost—you are ONLY allowed to leave the planet by stealing another vessel.',
    color: '#782d39', vibe: 'Wildcard',
  },
  {
    id: 'cha-12', label: 'BOSS DRIP ROBBERY', wheelLabel: 'STEAL DRIP', catId: 'chaos', category: 'Chaos',
    description: 'Take down an elite outlaw boss, strip his exact armor & helmet, and wear his stolen drip all night.',
    color: '#6c2944', vibe: 'Solo',
  },

  // ================= Collection (12 static + 5 dynamic quality ores) =================
  {
    id: 'col-1', label: 'VALAKKAR PEARL HUNT', wheelLabel: 'VALAKKAR PEARL', catId: 'collection', category: 'Collection',
    description: 'Venture into Pyro\'s storm zones and extract an Irradiated Valakkar Pearl (Grade AA or AAA).',
    color: '#1e705c', vibe: 'Endgame', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Irradiated Valakkar Pearl',
  },
  {
    id: 'col-2', label: 'APEX VALAKKAR FANG', wheelLabel: 'APEX FANG', catId: 'collection', category: 'Collection',
    description: 'Track and slay an Apex Valakkar (or raid a fresh kill) and pull an Irradiated Valakkar Fang (Apex).',
    color: '#1c6656', vibe: 'Endgame', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Irradiated Valakkar Fang',
  },
  {
    id: 'col-3', label: 'YORMANDI TROPHY EXTRACT', wheelLabel: 'YORMANDI PART', catId: 'collection', category: 'Collection',
    description: 'Hunt down a Yormandi and bring back an intact Yormandi Eye or Yormandi Tongue to your home freight elevator.',
    color: '#227660', vibe: 'Endgame', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Yormandi',
  },
  {
    id: 'col-4', label: 'KOPION HORN RUN', wheelLabel: 'KOPION HORNS', catId: 'collection', category: 'Collection',
    description: 'Clear a cave or wilderness den and collect 3 Tundra or Irradiated Kopion Horns without going down.',
    color: '#1a6254', vibe: 'Solo', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Kopion Horn',
  },
  {
    id: 'col-5', label: 'DASHBOARD PLUSHIE CREW', wheelLabel: 'PLUSHIE CREW', catId: 'collection', category: 'Collection',
    description: 'Tour planetary gift shops to rescue 3 distinct plushies (Pico, Finley, Francis, Stormwal) for your cockpit dash.',
    color: '#247a64', vibe: 'Solo', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Plush',
  },
  {
    id: 'col-6', label: 'COMP-BOARD HEIST', wheelLabel: 'COMP-BOARD', catId: 'collection', category: 'Collection',
    description: 'Infiltrate Checkmate, Orbituary, or Ruin Station Contested Zone and extract 1 fresh Executive Hangar Comp-Board.',
    color: '#1c6a5e', vibe: 'Endgame', navKind: 'executive_hangar', navLabel: 'Exec Hangar →',
  },
  {
    id: 'col-7', label: 'ASD DRIVE RECOVERY', wheelLabel: 'ASD DRIVE', catId: 'collection', category: 'Collection',
    description: 'Clear an Onyx / ASD research black site and escape with an ASD Secure Drive stowed in your pack.',
    color: '#207262', vibe: 'Endgame', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'ASD Secure Drive',
  },
  {
    id: 'col-8', label: 'WIKELO FAVOR EXCHANGE', wheelLabel: 'WIKELO FAVOR', catId: 'collection', category: 'Collection',
    description: 'Stack 50× MG Scrip, Council Scrip, or Carinite and turn them in at a Wikelo Emporium for 1 fresh Wikelo Favor.',
    color: '#267e66', vibe: 'Payday', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Wikelo Favor',
  },
  {
    id: 'col-9', label: 'VANDUUL SCRAP COLLECTOR', wheelLabel: 'VANDUUL SCRAP', catId: 'collection', category: 'Collection',
    description: 'Track rare outlaw/collector zones and extract Vanduul Plating or Vanduul Metal safely to your inventory.',
    color: '#1a6052', vibe: 'Endgame', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Vanduul',
  },
  {
    id: 'col-10', label: 'PRISTINE RELIC HUNTER', wheelLabel: 'PRISTINE MEDAL', catId: 'collection', category: 'Collection',
    description: 'Loot outposts and wrecks until you score any (Pristine) Medal or Tevarin War Service Marker.',
    color: '#227460', vibe: 'Wildcard', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Pristine',
  },
  {
    id: 'col-11', label: 'ZERO-TO-HERO DRIP SET', wheelLabel: 'LOOTED SET', catId: 'collection', category: 'Collection',
    description: 'Enter a hostile outpost in a bare undersuit and leave wearing a complete matching looted heavy armor set.',
    color: '#1e6c5a', vibe: 'Brutal', navKind: 'item_finder', navLabel: 'Item Finder →', navTarget: 'Armor',
  },
  {
    id: 'col-12', label: 'GALLEY SNACK SAFARI', wheelLabel: 'SNACK RUN', catId: 'collection', category: 'Collection',
    description: 'Track down 5 distinct rare Verse snacks/drinks (Ermer Ice Cream, Berry Slushie, Benny\'s) for your ship galley.',
    color: '#247862', vibe: 'Solo', navKind: 'item_finder', navLabel: 'Item Finder →',
  },
];

// Normalize category names cleanly
for (const entry of STATIC_FATES) {
  if ((entry.vibe as string) === 'Social') entry.vibe = 'Squad';
}
