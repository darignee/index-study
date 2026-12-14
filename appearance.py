"""Predefined themes, course colors and audio choices offered in the UI."""

THEMES = [
    {"id": "mono", "name": "Mono", "swatch": "#18181b", "note": "Black & white"},
    {"id": "graphite", "name": "Graphite", "swatch": "#4b5563", "note": "Cool charcoal"},
    {"id": "ocean", "name": "Ocean", "swatch": "#1d4ed8", "note": "Deep blue"},
    {"id": "forest", "name": "Forest", "swatch": "#15803d", "note": "Muted green"},
    {"id": "clay", "name": "Clay", "swatch": "#b45309", "note": "Warm earth"},
    {"id": "plum", "name": "Plum", "swatch": "#7e22ce", "note": "Soft violet"},
]

THEME_IDS = {theme["id"] for theme in THEMES}

ALARMS = [
    {"id": "chime", "name": "Chime", "note": "Three rising notes"},
    {"id": "bell", "name": "Bell", "note": "Ringing bell"},
    {"id": "pulse", "name": "Pulse", "note": "Short double beeps"},
    {"id": "classic", "name": "Classic alarm", "note": "Repeating alarm"},
    {"id": "soft", "name": "Soft tone", "note": "Gentle single tone"},
]
ALARM_IDS = {alarm["id"] for alarm in ALARMS}

AMBIENTS = [
    {"id": "none", "name": "None", "note": "Silent session"},
    {"id": "white", "name": "White noise", "note": "Even broadband noise"},
    {"id": "rain", "name": "Rain", "note": "Steady rainfall"},
    {"id": "ocean", "name": "Ocean waves", "note": "Slow rolling surf"},
    {"id": "wind", "name": "Gentle wind", "note": "Low moving air"},
    {"id": "fireplace", "name": "Fireplace", "note": "Crackling fire"},
    {"id": "study", "name": "Ambient study", "note": "Warm room hum"},
]
AMBIENT_IDS = {ambient["id"] for ambient in AMBIENTS}

# Background music is separate from timer white noise and the alarm.
MUSIC = [
    {"id": "none", "name": "None", "note": "Background music off"},
    {"id": "calm", "name": "Calm instrumental", "note": "Soft slow pads"},
    {"id": "lofi", "name": "Lo-fi study", "note": "Warm mellow loop"},
    {"id": "piano", "name": "Piano", "note": "Gentle repeating notes"},
    {"id": "ambient", "name": "Ambient", "note": "Drifting atmospheric tones"},
    {"id": "nature", "name": "Nature inspired", "note": "Breeze and birdsong"},
]
MUSIC_IDS = {music["id"] for music in MUSIC}

# Course accent colors used to distinguish timetable entries and course headers.
COURSE_COLORS = [
    {"id": "#18181b", "name": "Ink"},
    {"id": "#1d4ed8", "name": "Blue"},
    {"id": "#0f766e", "name": "Teal"},
    {"id": "#15803d", "name": "Green"},
    {"id": "#b45309", "name": "Amber"},
    {"id": "#b91c1c", "name": "Red"},
    {"id": "#7e22ce", "name": "Purple"},
    {"id": "#be185d", "name": "Rose"},
]
COURSE_COLOR_IDS = {color["id"] for color in COURSE_COLORS}

# Weekly analytics visualizations. The saved preference is per student.
CHART_TYPES = [
    {"id": "bar", "name": "Bar graph", "note": "Compare days at a glance"},
    {"id": "pie", "name": "Pie chart", "note": "Share of the week"},
    {"id": "line", "name": "Line graph", "note": "Daily changes"},
    {"id": "area", "name": "Area chart", "note": "Weekly trend"},
    {"id": "summary", "name": "Daily summary", "note": "Simple list"},
]
CHART_IDS = {chart["id"] for chart in CHART_TYPES}
