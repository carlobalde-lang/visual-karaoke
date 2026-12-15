"""Tutti i parametri tunabili del programma — modificali qui senza toccare la logica."""

# ============== AUDIO ==============
SAMPLE_RATE = 16000
CHUNK_SECONDS = 4.0            # finestra audio accumulata
ANALYSIS_HOP_SEC = 0.05        # finestra dell'analisi FFT (50 ms = ~20 update/sec)

# Beat detection
BEAT_HISTORY = 30              # ~1.5 s di storia bassi per la media
BEAT_THRESHOLD = 1.6           # bass > soglia * media recente → beat
BEAT_MIN_INTERVAL = 0.25       # secondi minimi tra due beat


# ============== KARAOKE: SHAZAM + LRCLIB ==============
SHAZAM_INTERVAL_SECONDS = 30.0   # ogni quanti secondi tentiamo di identificare (anche se è la stessa)
SHAZAM_AUDIO_SECONDS = 12.0      # quanto audio mandiamo a Shazam (12 s è il sweet spot)


# ============== STABLE DIFFUSION ==============
# Scegli il modello:
#  - "stabilityai/sd-turbo"    → ~3 GB VRAM, veloce, qualità media ← attivo
#  - "stabilityai/sdxl-turbo"  → ~6.5 GB VRAM, più lento ma qualità superiore
SD_MODEL = "stabilityai/sd-turbo"

IMG_SIZE_TEXT = 512                  # SDXL-Turbo è addestrato anche a 512, ma puoi provare 1024 se la GPU regge
IMG_SIZE_IDLE = 320                  # 256 = ultra fluido / 320 = bilanciato / 384 = lento

# Step di denoising:
#  1 → massima velocità
#  2 → ~1.7× più lento, immagini un po' più rifinite ← consigliato
#  3-4 → marginale, sopra non guadagna molto
NUM_STEPS = 2

GUIDANCE = 1.5                       # Con SDXL-Turbo usiamo un minimo di guidance (1.5-2.0) per attivare i negative prompt
NEGATIVE_PROMPT = "ugly, deformed, bad anatomy, text, sign, watermark, messy, blurry, low resolution, bad quality, noisy, glitchy, portrait, face, person, human"
IDLE_AFTER = 6.0
IDLE_WALK_STEPS = 24
PROMPT_CACHE_SIZE = 64


# ============== DISPLAY ==============
DISPLAY_W = 1280
DISPLAY_H = 720
START_FULLSCREEN = False
CROSSFADE_TEXT = 1.5                # dissolvenza in modalità testo
CROSSFADE_IDLE = 0.25               # dissolvenza in modalità idle (morphing fluido)

# Effetti visuali reattivi alla musica
BEAT_ZOOM_AMOUNT = 0.08             # 8 % di zoom-in sul beat
BEAT_ZOOM_DECAY = 5.0               # quanto velocemente decade lo zoom
ENERGY_PAN_AMOUNT = 30              # pan max in pixel modulato dall'energia
BASS_TINT_STRENGTH = 35             # max intensità tint caldo (0-255)
TREBLE_TINT_STRENGTH = 25           # max intensità tint freddo (0-255)
ENERGY_SMOOTHING = 0.85             # 0-1, più alto = più smooth (meno reattivo)

# Overlay testo karaoke
FONT_SIZE = 36                       # font riga corrente (grande)
FONT_SIZE_SMALL = 22                 # font righe prima/dopo
LYRIC_LINES_BEFORE = 2               # quante righe precedenti mostrare
LYRIC_LINES_AFTER = 3                # quante righe seguenti mostrare
LYRIC_HIGHLIGHT_COLOR = (255, 240, 130)  # giallo per la riga corrente
LYRIC_PAST_COLOR = (140, 140, 160)        # grigio per righe già passate
LYRIC_FUTURE_COLOR = (210, 210, 220)      # bianco-azzurro per righe future
LYRIC_BOX_ALPHA = 130                 # opacità box sfondo testi (0-255)
MANUAL_OFFSET_STEP = 0.5              # secondi di aggiustamento per ogni pressione di ←/→


# ============== MODIFICATORI DI MOOD (in base alla musica) ==============
# Questi vengono applicati IN AGGIUNTA al suffisso del preset corrente.
ENERGY_MOOD_LOW = "serene, soft, calm atmosphere"
ENERGY_MOOD_HIGH = "explosive, dynamic, intense"
BASS_MOOD = "deep dark atmosphere, heavy, dramatic"
TREBLE_MOOD = "bright sparkles, electric highlights"


# ============== PRESET DI STILE (premi S per cambiarli) ==============
# Ogni preset definisce il "suffix" applicato al testo della canzone e i pool
# di prompt astratti usati in idle mode. Aggiungine quanti vuoi.
STYLE_PRESETS = [
        {
        "name": "UltraRealistic",
        "suffix": "ultra photorealistic, 32k resolution, insane level of detail, razor sharp focus, cinematic natural lighting, lifelike textures, subsurface scattering, intricate micro details, hyperrealistic materials, shot on Arri Alexa 65 + Zeiss lens",
        "idle_calm": [
            "extreme close-up of morning dew on a spider web with perfect water droplets catching golden sunrise light",
            "peaceful misty mountain lake at dawn with perfect reflections and soft volumetric god rays",
            "hyperrealistic macro of human eye with intricate iris details and subtle moisture",
            "old wooden pier extending into calm turquoise ocean at golden hour, ultra detailed wood texture",
            "snow-covered ancient pine forest with individual needles visible and soft falling snow",
            "close-up of weathered leather journal and fountain pen on antique wooden desk with natural window light",
            "underwater coral reef with sunbeams piercing crystal clear water, ultra detailed marine life"
        ],
        "idle_energetic": [
            "massive ocean wave crashing with realistic water spray and dynamic motion, photorealistic",
            "lightning strike illuminating dramatic stormy sky over mountain range, hyperrealistic",
            "raging forest fire with realistic flames, embers and smoke at night, intense detail",
            "powerful waterfall cascading with realistic water physics and mist, golden hour lighting",
            "dramatic volcanic eruption with glowing lava and ash cloud, ultra photorealistic",
            "sandstorm sweeping through desert dunes with realistic particle detail and dramatic light",
            "thundering herd of horses running through vast plains kicking up dust, cinematic realism"
        ],
    },
    {
        "name": "Dreamlike",
        "suffix": "dreamlike surreal art, vibrant colors, cinematic lighting, highly detailed",
        "idle_calm": [
            "abstract flowing liquid colors, fluid dynamics, soft pastel",
            "ink in water blooming, slow motion, cinematic macro",
            "iridescent oil slick on water, rainbow reflections",
            "northern lights aurora borealis, ethereal glow",
            "smoke and mist intertwined, dreamlike atmosphere",
            "underwater bioluminescent jellyfish, deep ocean glow",
        ],
        "idle_energetic": [
            "psychedelic kaleidoscope pattern, fractal geometry, electric colors",
            "exploding paint splashes, vivid pigments, dynamic motion",
            "lightning storm in abstract space, electric arcs, intense",
            "molten lava flowing, fiery red orange, intense glow",
            "shattered glass with rainbow refraction, dynamic motion",
        ],
    },
    {
        "name": "Cyberpunk",
        "suffix": "cyberpunk aesthetic, neon glow, chromatic highlights, dark moody atmosphere, holographic accents, dramatic rim lighting, iridescent surfaces",
        "idle_calm": [
            "abstract neon glow in dark void, soft cyan and magenta",
            "holographic iridescent surface ripples, dreamy",
            "macro of rain droplets on glass with neon reflections",
            "soft glowing geometric shapes floating in dark space",
            "abstract dark composition with single bright neon accent line",
            "chromatic lens flare in deep black background",
        ],
        "idle_energetic": [
            "explosive abstract neon laser burst in dark void",
            "glitching digital chromatic aberration explosion",
            "wireframe geometry stretching to infinity, tron style",
            "electric storm of neon energy, intense purple and cyan",
            "data stream digital chaos, vivid neon trails",
            "abstract holographic shatter with rainbow refraction",
        ],
    },
    {
        "name": "Anime",
        "suffix": "anime style, manga illustration, vibrant cel-shaded colors, detailed, studio quality",
        "idle_calm": [
            "anime cherry blossom petals falling in spring breeze",
            "studio ghibli landscape, soft pastel sky, peaceful village",
            "anime night sky with shooting stars over countryside",
            "magical anime forest with glowing fireflies",
            "anime watercolor cloudscape at sunset",
        ],
        "idle_energetic": [
            "anime power explosion with energy waves, dynamic",
            "shonen anime fight scene, motion lines, vibrant",
            "anime magic spell with glowing runes and sparks",
            "anime mecha battle with lasers and explosions",
            "anime portal opening to another dimension",
        ],
    },
    {
        "name": "Oil Painting",
        "suffix": "oil painting, impressionist style, thick brushstrokes, classical art, museum quality",
        "idle_calm": [
            "impressionist painting of misty lake at dawn",
            "oil painting of rolling lavender fields, van gogh style",
            "classical landscape painting of autumn forest",
            "oil painting of moonlit ocean, romantic style",
            "impressionist garden painting with soft light",
        ],
        "idle_energetic": [
            "van gogh starry night with swirling sky, intense brushstrokes",
            "oil painting of stormy seascape, dramatic",
            "expressionist painting with bold colors and chaos",
            "oil painting of fire dancers, dynamic motion",
            "abstract expressionist canvas, splashes and energy",
        ],
    },
    {
        "name": "Vaporwave",
        "suffix": "vaporwave aesthetic, neon pink magenta and cyan gradient, retro 80s glow, dreamy soft focus, chromatic aberration, lo-fi nostalgia",
        "idle_calm": [
            "soft pink to cyan gradient, dreamy atmosphere",
            "iridescent holographic foil surface, soft glow",
            "abstract floating shapes in pastel pink sunset sky",
            "rippling pink and purple liquid, slow motion macro",
            "soft glowing geometric shapes, retro aesthetic",
            "vintage VHS noise gradient pink and cyan",
        ],
        "idle_energetic": [
            "explosive pink and cyan paint splashes mixing",
            "glitchy chromatic aberration burst, retro vibes",
            "kaleidoscope of neon pink purple, fast motion",
            "vibrant retrowave abstract color explosion",
            "fast motion blur of pink and cyan light trails",
            "shattered prism reflecting magenta and teal",
        ],
    },
    {
        "name": "Hyperreal",
        "suffix": "hyperrealistic, ultra detailed, sharp focus, natural lighting, intricate textures, 8k resolution, lifelike",
        "idle_calm": [
            "dewdrops on flower petals at dawn, intricate detail",
            "star trails over mountain silhouette, long exposure",
            "coral reef with sunbeams piercing crystal water",
            "misty forest at sunrise, ethereal mood",
            "soap bubble with rainbow surface, macro detail",
            "frost crystals on a leaf, hyperdetailed",
        ],
        "idle_energetic": [
            "lightning strike over stormy ocean, dramatic",
            "waves crashing against cliffs, dynamic spray",
            "fireworks explosion in night sky, bursting light",
            "volcanic eruption with lava flow, intense glow",
            "tornado over wheat field, dramatic clouds",
            "raging wildfire engulfing trees, intense heat",
        ],
    },
    {
        "name": "Watercolor",
        "suffix": "watercolor painting, soft edges, paper texture, gentle pigment bleeds, artistic",
        "idle_calm": [
            "watercolor painting of misty mountain landscape",
            "soft watercolor of cherry blossoms, japanese style",
            "watercolor wash of foggy harbor at dawn",
            "delicate watercolor of forest stream with leaves",
            "watercolor sunset over calm sea, peaceful",
        ],
        "idle_energetic": [
            "explosive watercolor splash, vibrant pigments mixing",
            "wild watercolor storm with dynamic ink bleeds",
            "abstract watercolor with bold color collisions",
            "watercolor fire dance with flowing motion",
            "watercolor cosmic nebula, swirling colors",
        ],
    },
    {
        "name": "Cinematic",
        "suffix": "cinematic atmosphere, dramatic moody lighting, color graded, hyperrealistic, anamorphic widescreen composition, film aesthetic, shallow depth of field",
        "idle_calm": [
            "misty forest in golden hour light, cinematic stillness",
            "empty street at dawn, moody atmosphere",
            "ethereal landscape with morning fog rolling in",
            "water surface with soft light reflections, contemplative",
            "darkened room with single beam of window light",
            "lone tree silhouetted against fading sky",
        ],
        "idle_energetic": [
            "stormy seascape with crashing waves at sunset",
            "rain-soaked highway with streaks of light",
            "fire and embers floating in dark abstract scene",
            "thunder clouds rolling over mountains, dramatic",
            "smoke and sparks swirling through dark space",
            "lightning illuminating a dense rainforest, dramatic",
            "geyser eruption with steam catching golden light",
        ],
    },
    {
        "name": "Street Art",
        "suffix": "street art mural style, spray paint texture, bold black outlines, vivid colors, paint drips, banksy-inspired stencil aesthetic, mural on urban wall",
        "idle_calm": [
            "stencil mural of a person walking, banksy style",
            "graffiti mural of an animal in vibrant colors on brick",
            "street art portrait silhouette painted on concrete",
            "mural of birds in flight, spray paint with drips",
            "stencil street art of a child reaching upward",
            "graffiti scene of musicians on a city wall",
        ],
        "idle_energetic": [
            "explosive mural of a dancer mid-jump, dynamic",
            "street art of running figures with motion lines",
            "graffiti scene of skaters in bold colors",
            "vibrant mural of a screaming face stencil, intense",
            "energetic street art of cyclists in motion blur",
            "wild graffiti mural of a roaring animal, vivid",
        ],
    },
    {
        "name": "Pixel Art",
        "suffix": "pixel art, 16-bit retro game aesthetic, crisp pixel details, vibrant limited color palette, detailed sprite work",
        "idle_calm": [
            "pixel art landscape with retro game feel, peaceful",
            "16-bit pixel forest with soft palette",
            "pixel art floating islands in a calm sky",
            "pixel art crystal cave with glowing gems",
            "pixel art underwater scene with bubbles, serene",
            "pixel art village at dusk, warm tones",
        ],
        "idle_energetic": [
            "8-bit explosion with dynamic pixel motion",
            "pixel art fire and lightning, vivid",
            "pixel art battle with energy beams and sparks",
            "glitchy pixel chaos, retro game aesthetic",
            "pixel art lava flow with bright magma",
            "pixel art boss fight with intense effects",
        ],
    },
    {
        "name": "Pop Art",
        "suffix": "pop art style, bold flat colors, halftone dots, comic book aesthetic, vivid contrast, andy warhol inspired, screenprint look",
        "idle_calm": [
            "pop art abstract composition with bold flat shapes",
            "warhol-style repeating pattern in soft palette",
            "halftone dotted background with vivid color blocks",
            "pop art retro illustration, gentle motion",
            "minimalist pop art geometry, balanced",
            "soft pop art pattern with pastel tones",
        ],
        "idle_energetic": [
            "explosive pop art burst with bold primary colors",
            "pop art lightning with halftone explosions",
            "warhol-style vivid color explosion, vibrant",
            "pop art KABOOM with action lines",
            "dynamic pop art collage, vibrant chaos",
            "screaming pop art comic panel, bold inks",
        ],
    },
    {
        "name": "Comic Book",
        "suffix": "comic book illustration, bold inked outlines, dynamic composition, ben-day dots, vibrant flat colors, superhero comic aesthetic, halftone shading",
        "idle_calm": [
            "comic book panel with calm dramatic scene",
            "inked comic art with soft shading and atmosphere",
            "graphic novel style serene landscape",
            "comic book splash page, quiet contemplative moment",
            "ink and color comic art, peaceful mood",
            "noir comic panel with subtle shadows",
        ],
        "idle_energetic": [
            "explosive comic book action panel, KABOOM",
            "superhero comic with energy blasts, vivid",
            "fast-paced inked battle scene, motion lines",
            "comic book splash with dramatic motion",
            "high-action graphic novel panel, dynamic",
            "comic explosion with bold sound effects",
        ],
    },
    {
        "name": "Renaissance",
        "suffix": "renaissance oil painting, chiaroscuro lighting, classical style, museum masterpiece, rich detailed textures, golden hour glow",
        "idle_calm": [
            "renaissance landscape bathed in golden hour light",
            "classical still life with fruit and drapery, soft shadows",
            "renaissance painting of serene valley with distant village",
            "old master oil painting of misty river at dawn",
            "classical atmospheric landscape with distant hills",
            "baroque interior with single candle light, peaceful",
            "renaissance painting of flowers in ceramic vase",
        ],
        "idle_energetic": [
            "baroque painting of stormy heavens with dramatic clouds",
            "renaissance painting of crashing waterfall, intense",
            "classical oil painting of tempestuous sea at sunset",
            "baroque painting of windswept forest under dark sky",
            "dramatic baroque landscape with lightning and rain",
            "renaissance painting of erupting volcano, chiaroscuro",
            "old master painting of stormy mountain range",
        ],
    },
    {
        "name": "Charcoal Sketch",
        "suffix": "charcoal sketch on white paper, monochrome black and grey, expressive strokes, smudged shading, traditional drawing, hand-drawn",
        "idle_calm": [
            "charcoal sketch of misty landscape, soft strokes",
            "monochrome pencil drawing of quiet scene",
            "graphite sketch with soft shading, contemplative",
            "charcoal drawing of forest at dusk",
            "soft charcoal abstract composition",
            "delicate pencil sketch of botanical study",
        ],
        "idle_energetic": [
            "dynamic charcoal sketch with bold strokes",
            "expressive ink splash on white paper, energetic",
            "charcoal storm with dramatic dark contrasts",
            "fast gestural sketch with motion energy",
            "charcoal explosion of dark and light",
            "wild scribbled energy in monochrome",
        ],
    },
    {
        "name": "Low Poly 3D",
        "suffix": "low poly 3D art, geometric flat shading, faceted polygonal surfaces, minimalist modern design, clean angular aesthetic",
        "idle_calm": [
            "low poly mountains in soft gradient sky",
            "minimalist low poly forest, peaceful palette",
            "geometric polygon landscape at sunset",
            "low poly crystals with flat shading",
            "polygonal abstract composition, balanced",
            "low poly islands floating in soft sky",
        ],
        "idle_energetic": [
            "explosive low poly fire with sharp shards",
            "geometric storm with intense angles",
            "dynamic polygonal explosion in deep space",
            "low poly chaos with bold colors and motion",
            "high-energy polygon art with motion blur",
            "low poly lightning strike with neon edges",
        ],
    },
    {
        "name": "Surrealist",
        "suffix": "surrealist art, dreamlike impossible geometry, melting forms, salvador dali inspired, symbolic imagery, otherworldly atmosphere",
        "idle_calm": [
            "surrealist melting clocks in vast desert",
            "dreamlike floating islands with impossible perspective",
            "surrealist landscape with multiple moons in pastel sky",
            "dali-inspired abstract composition, ethereal",
            "magritte-style mysterious quiet scene",
            "surreal staircase to nowhere, calm mood",
        ],
        "idle_energetic": [
            "explosive surrealist chaos with impossible geometry",
            "surrealist storm with melting forms and intense color",
            "wild dreamlike vision with vivid swirling shapes",
            "dynamic surrealist composition, intense imagery",
            "surrealist fire and water mixing in impossible ways",
            "frenzied dream of cascading impossible objects",
        ],
    },
    {
        "name": "Psychedelic",
        "suffix": "psychedelic 60s art, swirling patterns, vivid trippy colors, fractal kaleidoscope, mind-bending visuals, tie-dye aesthetic",
        "idle_calm": [
            "psychedelic swirling soft pastel patterns",
            "kaleidoscope tie-dye gentle motion",
            "trippy fractal patterns in soft palette",
            "abstract psychedelic flow, calm hypnotic",
            "60s poster art with gentle swirls",
            "lava lamp colors moving slowly, mesmerizing",
        ],
        "idle_energetic": [
            "explosive psychedelic kaleidoscope of vivid colors",
            "wild acid trip fractal explosion",
            "trippy psychedelic chaos, intense motion",
            "vibrant 60s psychedelic burst with swirls",
            "mind-bending vivid pattern explosion",
            "raging tie-dye storm with electric pulses",
        ],
    },
    {
        "name": "Dark Fantasy",
        "suffix": "dark fantasy art, gothic atmosphere, moody dramatic lighting, mystical horror aesthetic, deep shadows, ominous mood, atmospheric fog",
        "idle_calm": [
            "dark fantasy misty forest with ominous fog",
            "gothic cathedral interior in dim violet light",
            "dark mystical lake under crescent moon",
            "haunted ruins in pale moonlight, brooding",
            "shadowy dark fantasy castle in mist",
            "ancient gothic tree silhouette against pale fog",
        ],
        "idle_energetic": [
            "dark fantasy storm with lightning and chaos",
            "gothic battlefield scene, dramatic and intense",
            "dark magic explosion with violet and crimson energy",
            "fierce dark fantasy beast emerging from shadows",
            "epic dark fantasy duel, dramatic lighting",
            "raging dark magic vortex, sinister glow",
        ],
    },
    {
        "name": "Cosmic",
        "suffix": "cosmic space art, nebula colors, galactic atmosphere, stardust and starlight, deep space majesty, astronomical wonder",
        "idle_calm": [
            "soft nebula with pastel cosmic colors",
            "distant galaxy with gentle starlight",
            "cosmic dust clouds, peaceful and ethereal",
            "starfield with quiet beauty, deep space",
            "soft aurora-like cosmic gases drifting",
            "spiral galaxy from far away, serene",
        ],
        "idle_energetic": [
            "supernova explosion with intense cosmic energy",
            "galactic storm with swirling vivid colors",
            "cosmic black hole with light bending dramatically",
            "interstellar chaos with bright explosions",
            "nebula tempest with vivid colors and motion",
            "comet streaking across vibrant space",
        ],
    },
    {
        "name": "Glitch Art",
        "suffix": "glitch art aesthetic, datamosh distortion, pixel corruption, chromatic aberration, broken digital signal, vhs artifacts, scanlines",
        "idle_calm": [
            "subtle glitch corruption on abstract gradient",
            "soft datamosh smearing colors slowly",
            "vhs static with gentle color shifts",
            "abstract glitch with calm digital artifacts",
            "gentle pixel sorting on soft palette",
            "slow chromatic ghost in dark space",
        ],
        "idle_energetic": [
            "intense glitch explosion with broken pixels",
            "violent datamosh distortion, chaotic colors",
            "fast vhs corruption with chromatic chaos",
            "wild glitch art with electric energy",
            "explosive digital signal corruption",
            "frenetic pixel chaos with neon flashes",
        ],
    },
    {
        "name": "Stained Glass",
        "suffix": "stained glass window art, vibrant translucent panels, lead outlines, cathedral aesthetic, jewel-tone colors, light streaming through",
        "idle_calm": [
            "soft stained glass with gentle light through it",
            "abstract stained glass pattern in jewel tones",
            "cathedral window with serene composition",
            "stained glass mosaic with calm geometric pattern",
            "gentle backlit stained glass abstract",
            "muted stained glass rosette pattern",
        ],
        "idle_energetic": [
            "explosive stained glass shattering, vibrant",
            "dynamic stained glass with bold patterns",
            "stained glass storm with bright jewel colors",
            "vivid kaleidoscope stained glass burst",
            "high-contrast stained glass with intense colors",
            "dramatic stained glass scene, fiery palette",
        ],
    },
    {
        "name": "Sumi-e",
        "suffix": "sumi-e japanese ink painting, minimalist black ink on rice paper, zen aesthetic, expressive brushstrokes, traditional asian art",
        "idle_calm": [
            "sumi-e ink painting of misty mountains",
            "zen ink wash of bamboo, minimalist",
            "japanese ink painting of quiet pond",
            "minimal sumi-e of single tree branch",
            "ink wash landscape with soft fog",
            "delicate ink painting of plum blossoms",
        ],
        "idle_energetic": [
            "dynamic sumi-e ink splash with energy",
            "expressive ink brush strokes, fast and bold",
            "wild ink wash storm with motion",
            "sumi-e dragon ink painting, dynamic",
            "explosive ink splatter on rice paper",
            "raging ink waves crashing in dramatic strokes",
        ],
    },
    {
        "name": "Risograph",
        "suffix": "risograph print, 2-color limited palette, halftone texture, screenprint aesthetic, vibrant fluorescent inks, paper grain",
        "idle_calm": [
            "risograph print of quiet landscape, 2-tone",
            "minimal riso print with fluorescent pink and blue",
            "soft risograph illustration of nature",
            "2-color riso print with gentle composition",
            "vintage risograph poster, peaceful",
            "riso illustration of plants, simple palette",
        ],
        "idle_energetic": [
            "explosive risograph print with vibrant 2-tone",
            "dynamic riso illustration with bold motion",
            "fluorescent risograph chaos, fast pace",
            "2-color riso explosion with halftone",
            "vibrant screenprint with energetic motion",
            "punk risograph zine art with raw energy",
        ],
    },
    {
        "name": "Liquid Marble",
        "suffix": "liquid marble pattern, swirled paint, fluid abstract art, marbled paper texture, ebru style, smooth flowing colors",
        "idle_calm": [
            "soft liquid marble with pastel swirls",
            "calm ebru marbling with gentle currents",
            "abstract fluid art with soft color blend",
            "marbled paper with quiet patterns",
            "slow flowing liquid colors, peaceful",
            "creamy marbled texture in muted tones",
        ],
        "idle_energetic": [
            "explosive liquid marble with vivid colors",
            "dynamic fluid art with swirling chaos",
            "wild ebru marbling, fast motion",
            "vibrant liquid colors mixing energetically",
            "high-contrast marble explosion",
            "raging fluid storm of jewel-tone marble",
        ],
    },
    {
        "name": "Nature Macro",
        "suffix": "extreme close-up nature shot, hyperdetailed organic textures, natural light, soft bokeh, intricate biological detail",
        "idle_calm": [
            "macro of moss with morning dew, lush detail",
            "intricate spider web with droplets at dawn",
            "fern leaves unfurling in soft light",
            "macro of butterfly wing scales, iridescent",
            "tiny mushroom forest on forest floor, ethereal",
            "close-up of flower petals with soft bokeh",
        ],
        "idle_energetic": [
            "macro of pollen burst in sunlight",
            "intense close-up of crashing water droplets",
            "rapid bloom of flower unfolding, hyperdetailed",
            "swarm of bees in motion blur, vivid",
            "close-up of fire eating through wood, intense",
            "bursting seed pod in macro detail",
        ],
    },
    {
        "name": "Holographic",
        "suffix": "iridescent holographic surface, prismatic rainbow reflections, chrome shimmer, futuristic foil aesthetic, opalescent gradient",
        "idle_calm": [
            "soft iridescent gradient, dreamy holographic",
            "slow flowing chrome reflections, calm",
            "opalescent abstract waves in pastel rainbow",
            "iridescent bubble surface, gentle shimmer",
            "soft holographic foil with quiet patterns",
            "calm prismatic glow in dark space",
        ],
        "idle_energetic": [
            "explosive holographic burst with rainbow chrome",
            "dynamic iridescent ribbons in motion",
            "vibrant prismatic shattering, electric",
            "wild holographic chaos with rainbow refraction",
            "shimmering chrome explosion with intense colors",
            "fast iridescent shockwave radiating outward",
        ],
    },

    # ============ PRESET LEGATI A GENERI MUSICALI ============
    {
        "name": "Reggae",
        "suffix": "reggae aesthetic, rasta colors red yellow green, tropical jamaican vibes, sun-bleached vibrant, hand-painted mural style, dub atmosphere",
        "idle_calm": [
            "tropical beach with palm trees at sunset, reggae mood",
            "lush jamaican rainforest with vivid greens",
            "smoke drifting through soft yellow light, dub atmosphere",
            "rasta colors painted on weathered wood",
            "soft tropical garden with hibiscus flowers",
            "calm bamboo grove in warm golden light",
        ],
        "idle_energetic": [
            "vibrant tropical festival with rasta flags waving",
            "explosive splash of red yellow green paint",
            "energetic dancehall scene with bright stage lights",
            "tropical storm with vivid colors and motion",
            "dynamic reggae mural with bold colors",
            "carnival energy with rasta-color streamers flying",
        ],
    },
    {
        "name": "Hip Hop",
        "suffix": "hip hop urban aesthetic, gold accents, bold graphic design, vibrant graffiti elements, luxurious dripping textures, street culture",
        "idle_calm": [
            "gold chain on velvet, hip hop luxury aesthetic",
            "urban rooftop at golden hour, hazy",
            "graffiti-covered brick wall in soft light",
            "vintage boombox on concrete, hip hop nostalgia",
            "drip art with gold and black, luxe",
            "abandoned subway station with soft neon",
        ],
        "idle_energetic": [
            "exploding gold confetti, hip hop energy",
            "dynamic urban scene with motion blur and graffiti",
            "bursting gold splash with bold colors",
            "energetic concert lights, hip hop vibe",
            "dripping gold liquid in motion, luxurious chaos",
            "vivid graffiti explosion with bold tags",
        ],
    },
    {
        "name": "Punk",
        "suffix": "punk rock aesthetic, distressed textures, ripped paper, safety pins, anarchic raw DIY style, black red and white palette, gritty xerox print",
        "idle_calm": [
            "distressed punk zine page in muted tones",
            "ripped poster on brick wall, weathered",
            "stark black and white photocopy aesthetic",
            "weathered punk patch with frayed edges",
            "crumpled paper with raw distressed texture",
            "muted graffiti on brick, punk style",
        ],
        "idle_energetic": [
            "explosive punk poster with bold black and red",
            "energetic mosh pit silhouettes with motion",
            "wild distressed punk zine page with chaos",
            "violent splash of red ink, raw punk",
            "chaotic xerox punk collage with strong contrast",
            "bold anarchic graphic with motion lines",
        ],
    },
    {
        "name": "Metal",
        "suffix": "heavy metal aesthetic, dark gothic atmosphere, dramatic chiaroscuro lighting, intricate metallic textures, fire and brimstone, fantasy album art style",
        "idle_calm": [
            "dark gothic cathedral with mist",
            "moody metal aesthetic with dim red light",
            "ancient runes glowing softly in dark stone",
            "metallic skull illuminated by single candle",
            "dark mountain peaks in stormy clouds",
            "smoldering embers on dark stone surface",
        ],
        "idle_energetic": [
            "explosive flames bursting from darkness",
            "lightning striking dark gothic spires",
            "raging fire and embers in motion",
            "metal dragon breathing fire, fantasy art",
            "dynamic black metal album cover aesthetic",
            "energetic storm of fire and dark clouds",
        ],
    },
    {
        "name": "Jazz",
        "suffix": "jazz aesthetic, smoky atmosphere, sepia and warm amber tones, vintage jazz club, soft moody lighting, art deco accents, intimate noir",
        "idle_calm": [
            "smoky jazz bar in warm dim light, peaceful",
            "vintage gramophone bathed in sepia tones",
            "art deco pattern with gold accents, calm",
            "soft jazz club booth with red velvet seats",
            "smoke curling through warm yellow light",
            "vintage piano in moody atmospheric light",
        ],
        "idle_energetic": [
            "energetic jazz band silhouettes in motion",
            "vibrant art deco fan pattern, dynamic",
            "smoke and gold particles swirling, intense",
            "fast moving jazz hands silhouettes",
            "bursting jazz energy with brass tones",
            "improvised dynamic abstract jazz painting",
        ],
    },
    {
        "name": "Electronic",
        "suffix": "electronic music aesthetic, laser geometry, glowing wireframes, futuristic club lighting, vibrant LED palette, holographic accents",
        "idle_calm": [
            "single laser beam piercing dark fog",
            "geometric wireframe shape rotating slowly",
            "soft LED glow in dark club space",
            "calm holographic gradient, electronic vibe",
            "minimal abstract laser composition",
            "neon geometric shape floating in dark void",
        ],
        "idle_energetic": [
            "explosive laser show with vibrant beams",
            "energetic geometric explosion of light",
            "dynamic wireframe geometry in motion",
            "club rave with bright strobe and lasers",
            "vivid LED pattern bursting outward",
            "fast neon trails in dark space, EDM energy",
        ],
    },
    {
        "name": "Disco",
        "suffix": "disco aesthetic, mirror ball reflections, sequin shimmer, dance floor lights, glittery 70s glamour, sparkly metallic palette",
        "idle_calm": [
            "single mirror ball with soft reflections",
            "glittery sequins in soft warm light",
            "calm disco floor with gentle light squares",
            "vintage disco poster, faded glamour",
            "soft golden sparkles in dark space",
            "rotating mirror ball casting peaceful patterns",
        ],
        "idle_energetic": [
            "explosive mirror ball light show, vivid",
            "dynamic disco dance floor with rotating lights",
            "shimmering sequin storm in motion",
            "glittery 70s disco party energy",
            "vibrant rainbow disco lights, fast motion",
            "fast confetti and sparkles, party vibe",
        ],
    },
    {
        "name": "R&B Soul",
        "suffix": "R&B soul aesthetic, velvet textures, warm candlelight, deep burgundy and gold palette, intimate sensual mood, smooth gradients, romantic atmosphere",
        "idle_calm": [
            "velvet curtain in warm candlelight",
            "rose petals on dark wood, intimate mood",
            "soft burgundy and gold gradient",
            "candle flame in dark space, romantic",
            "silk fabric flowing in slow motion",
            "warm sunset light through sheer curtain",
        ],
        "idle_energetic": [
            "vibrant fabric swirling in passionate motion",
            "explosive rose petals in warm light",
            "dynamic silk waves in burgundy tones",
            "intense candle flames dancing",
            "energetic warm color swirl, soulful",
            "passionate liquid gold and red flowing",
        ],
    },
    {
        "name": "Lo-fi",
        "suffix": "lo-fi aesthetic, cozy warm tones, soft grain texture, anime-inspired chill vibes, study cafe atmosphere, rainy mood, soft pastels",
        "idle_calm": [
            "cozy desk with plants and warm lamp light",
            "rain on window with soft city lights outside",
            "calm cafe interior with soft afternoon light",
            "stack of books with steaming tea, cozy",
            "lofi cafe scene at night, peaceful",
            "soft pastel sunset through window",
        ],
        "idle_energetic": [
            "swirling rain with vivid neon city lights",
            "energetic rain storm with bright reflections",
            "anime-style cityscape at night, dynamic",
            "vibrant lofi cafe with motion blur",
            "lively street with warm lights and umbrellas",
            "bright neon signs glowing in pouring rain",
        ],
    },
    {
        "name": "Synthwave",
        "suffix": "synthwave aesthetic, neon sunset, retro outrun style, chrome highlights, palm silhouettes, retro grid lines, magenta and cyan glow",
        "idle_calm": [
            "synthwave sun setting behind grid horizon",
            "neon palm tree silhouettes against pink sky",
            "outrun highway disappearing into pink haze",
            "retro car silhouette under neon sunset",
            "calm synthwave mountain range, glowing",
            "single neon dolphin outline against magenta sky",
        ],
        "idle_energetic": [
            "synthwave car racing through neon tunnel",
            "explosive retrowave sunset, vivid",
            "neon grid stretching into bright sun, dynamic",
            "fast outrun chase with motion blur",
            "retro 80s laser sun rays, vibrant",
            "high speed synthwave scene, intense glow",
        ],
    },
    {
        "name": "Tropical",
        "suffix": "tropical bossa nova aesthetic, golden hour beach light, palm tree shadows, warm sand tones, dreamy summer atmosphere, soft sun-kissed grain",
        "idle_calm": [
            "calm beach at sunset with palm silhouettes",
            "tropical lagoon with gentle ripples",
            "warm sand with soft shadow patterns",
            "hammock between palm trees at dusk",
            "soft tropical breeze through palm leaves",
            "peaceful coastline at golden hour",
        ],
        "idle_energetic": [
            "tropical waves crashing in warm sunset light",
            "exotic carnival of colors and motion",
            "dynamic palm trees in wind storm",
            "energetic tropical dance scene, bright colors",
            "vibrant tropical festival in motion",
            "splashing turquoise waves at golden hour",
        ],
    },
    {
        "name": "Ambient",
        "suffix": "ambient music aesthetic, vast atmospheric landscape, ethereal lighting, drone-like minimalism, soft drifting clouds, contemplative mood, infinite space",
        "idle_calm": [
            "vast empty desert under soft pale sky",
            "infinite ocean with low fog",
            "endless sky with single cloud, minimalist",
            "ambient mountain range in pastel light",
            "soft mist drifting over still lake",
            "minimal abstract horizon, contemplative",
        ],
        "idle_energetic": [
            "drifting ambient cloud storm with subtle motion",
            "vast cosmic landscape with ethereal light",
            "atmospheric storm rolling slowly across plains",
            "shimmering aurora above empty terrain",
            "expansive sky with dramatic cloud movement",
            "vast turbulent sea under heavy clouds",
        ],
    },
    {
        "name": "Drum and Bass",
        "suffix": "drum and bass aesthetic, dark warehouse rave, neon ultraviolet, motion blur, sub-bass shockwaves, fast-paced glitch energy, underground jungle vibes",
        "idle_calm": [
            "dark warehouse interior with single neon strip light",
            "minimalist neon glow in concrete tunnel",
            "abstract bass frequency waves rippling slowly",
            "underground rave venue empty before the crowd",
            "deep purple haze drifting in dark warehouse",
            "subwoofer silhouette in low ultraviolet light",
            "jungle foliage with neon backlight, still",
        ],
        "idle_energetic": [
            "explosive drum and bass rave with strobe lights",
            "neon laser chaos in dark warehouse, motion blur",
            "fast motion blur of jungle vines and ultraviolet",
            "intense sub-bass shockwave radiating outward",
            "frenetic glitch art with breakbeat energy",
            "vivid ultraviolet light show with fast motion trails",
            "wild raver silhouettes against strobing lights",
        ],
    },
    {
        "name": "Indie Rock Pop",
        "suffix": "indie rock aesthetic, gritty film grain, vibrant indie pop colors, garage band vibe, raw energy, alternative music video style",
        "idle_calm": [
            "a vintage electric guitar leaning against an amplifier in a sunlit room",
            "indie band playing in a cozy garage with soft warm light",
            "cassette tapes scattered on a wooden floor",
            "a polaroid photo of a concert on a wall",
            "neon sign 'ROCK' glowing softly in a dark bar",
        ],
        "idle_energetic": [
            "a crowd at an indie rock concert with colorful stage lights and fog",
            "guitarist jumping on stage with dynamic motion blur",
            "explosion of colorful guitar picks and musical notes",
            "spinning vinyl record with bright neon reflections",
            "rock band performing with intense strobe lights and energy",
        ],
    },
    {
        "name": "Steampunk",
        "suffix": "steampunk aesthetic, brass and copper gears, steam pipes, Victorian industrial design, sepia and amber lighting, intricate clockwork mechanisms, cinematic atmosphere",
        "idle_calm": [
            "antique clocks with exposed gears ticking softly in a dimly lit room",
            "a brass compass resting on a yellowed old world map",
            "giant airships flying through golden mist at sunset",
        ],
        "idle_energetic": [
            "explosions of steam and bright sparks in a factory",
            "industrial machinery in frantic high-speed motion",
            "powerful lightning generated by massive Tesla coils",
        ],
    },
    {
        "name": "90s Grunge MTV",
        "suffix": "90s music video aesthetic, heavy film grain, VHS artifacts, distressed textures, high contrast raw lighting, grunge style, alternative rock vibe",
        "idle_calm": [
            "a vintage CRT TV turned on in a dark room with static noise",
            "torn concert posters on a weathered brick wall",
            "a pile of old audio cassette tapes on the floor",
        ],
        "idle_energetic": [
            "psychedelic video distortions and datamoshing effects",
            "thick smoke and saturated colorful strobe lights",
            "shaky handheld camera footage of a rock band",
        ],
    },
    {
        "name": "Art Nouveau",
        "suffix": "Art Nouveau style, elegant flowing curves, floral and organic patterns, soft pastel and gold palette, Alphonse Mucha inspired, graceful and decorative",
        "idle_calm": [
            "water lilies floating on a calm mirror-like pond",
            "flowering branches slowly intertwining in a soft breeze",
            "elegant stained glass window with detailed floral motifs",
        ],
        "idle_energetic": [
            "golden flowing lines moving like waves in dark space",
            "a vortex of colorful petals and autumn leaves",
            "natural geometric motifs blooming and growing rapidly",
        ],
    },
]


# ============== ANTI-ALLUCINAZIONI ==============
HALLUCINATION_BLACKLIST = [
    "thank you for watching", "thanks for watching", "thank you so much for watching",
    "subscribe to", "like and subscribe", "don't forget to subscribe",
    "see you in the next", "see you next time",
    "grazie per aver guardato", "iscrivetevi al canale", "iscriviti al canale",
    "ci vediamo nel prossimo", "ci vediamo alla prossima",
    "music playing", "[music]", "♪", "♫",
    "you", ".", "...",
]
