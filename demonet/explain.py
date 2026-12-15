"""Model driver (feature) -> what it means and what to change. Used for the dashboard and the scoring CLI."""
import re

TEXT = {
    "title_boiler": ("Titles reuse the same template words", "Write titles from the video's own angle; rotate several genuinely different formats."),
    "top_pattern_share": ("Most titles follow one pattern", "Break the single title formula: questions, problems, comparisons, outcomes."),
    "title_jaccard": ("Titles overlap heavily with each other", "Make each title name what is new in that video."),
    "title_len_std": ("All titles are about the same length", "Let titles vary with the topic instead of a fixed template."),
    "desc_boiler": ("Descriptions are mostly repeated text", "Lead every description with a unique summary of that video's findings."),
    "desc_empty": ("Videos have no description", "Write a real description per video."),
    "desc_affiliate": ("Affiliate links in every description", "Keep affiliate links, but make the video's own analysis the main value."),
    "desc_ai_mention": ("Descriptions mention AI tools", "Disclose AI use where required, and show the human work (research, judgment)."),
    "desc_credit": ("Descriptions credit outside footage", "Cut the share of runtime that is other people's footage; add your own visuals."),
    "chan_desc_ai": ("The channel describes itself as AI", "Present the channel around its editorial point of view, not the tool."),
    "thumb_sim_mean": ("Thumbnails look alike", "Vary thumbnail layout, colour and subject."),
    "thumb_sim_p90": ("Many near-identical thumbnails", "Stop reusing one thumbnail template for every upload."),
    "clip_self_sim": ("Thumbnails show the same kind of image every time", "Vary what the thumbnails show."),
    "dur_cv": ("Every video is about the same length", "Let length follow the content; uniform length reads as an assembly line."),
    "dur_gt60": ("Many videos over an hour", "Hours-long loops and compilations are a classic repetitive-content pattern."),
    "dur_lt4": ("Mostly very short long-form videos", "Short, thin long-form videos are easier to judge as low-effort."),
    "uploads_per_day": ("High upload pace", "Upload less often with more work per video."),
    "same_minute_share": ("Uploads go public at the same minute every time", "Vary publish times; scheduler-exact timing is a bot-like signal."),
    "on_the_hour": ("Uploads land exactly on the hour", "Vary publish times by a few minutes."),
    "gap_cv": ("Perfectly regular upload gaps", "Machine-regular cadence is a mass-production signal."),
    "tod_spread_h": ("Upload time of day", "Vary publish times."),
    "min_gap_h": ("Uploads bunch together", "Space uploads out."),
    "shorts_share": ("Share of Shorts", "Make sure Shorts are original, not cut-downs of the same long videos or others' clips."),
    "rss_short_share": ("Recent uploads are mostly Shorts", "Make sure Shorts add something new."),
    "zs_ai_art": ("Thumbnails look AI-generated", "Use real photos, your own graphics, or clearly edited art; disclose realistic AI."),
    "zs_face": ("No human face on thumbnails", "Faceless is allowed, but show human presence somewhere (voice, opinion, on-camera moments)."),
    "zs_movie": ("Thumbnails are film/TV stills", "Movie-clip channels are the core reused-content target: add commentary and transform the footage."),
    "zs_game": ("Thumbnails are game footage", "Raw gameplay with little commentary reads as reused/low-effort."),
    "zs_stock": ("Thumbnails are stock-style photos", "Stock-photo slideshows with TTS read as templated."),
    "zs_product": ("Thumbnails are product shots", "Product-listing visuals read as reused material; add your own testing footage."),
    "zs_text": ("Thumbnails are text on a plain background", "Text-card thumbnails go with low-effort slideshow formats."),
    "zs_cartoon": ("Cartoon/animation thumbnails", "Animated channels are fine when the animation is your own."),
    "zs_anime": ("Anime thumbnails", "Anime clip channels are a reused-content target."),
    "zs_screenshot": ("Screenshot thumbnails", "Screen-capture-only content needs real commentary."),
    "title_digit": ("Numbers in almost every title (years, Top 5, model numbers)", "Not every title needs a number or year; vary the formula."),
    "title_caps": ("Lots of capital letters in titles", "Use normal capitalisation."),
    "title_len_mean": ("Title length", "-"),
    "title_nonascii": ("Non-English characters in titles", "-"),
    "desc_len": ("Description length", "-"),
    "desc_links": ("Many links in descriptions", "Fewer links, more of the video's own content in the description."),
    "desc_hashtags": ("Many hashtags in descriptions", "Use a few relevant hashtags, not a block of them."),
    "desc_chapters": ("Chapters in descriptions", "-"),
    "desc_social": ("Social links in descriptions", "-"),
    "dur_log_med": ("Typical video length", "-"),
    "family_safe": ("Family-safe flag", "-"),
    "age_restricted": ("Age-restricted videos", "Age-restricted content is a separate monetization limit."),
    "cc_license": ("Videos are Creative Commons licensed", "-"),
    "log_subs": ("Channel size", "Bigger channels get human review more often; small ones get automated decisions."),
    "log_med_views_long": ("Views per video", "Low views per upload alongside high output look like mass production."),
    "views_per_sub": ("Views relative to subscribers", "-"),
    "views_recent_vs_older": ("Recent videos vs older ones", "A drop can mean the system already demotes the channel."),
    "manual_captions": ("No human-made captions", "Upload your own captions; it is cheap evidence of human work."),
    "chapters": ("Chapters", "-"),
    "like_rate": ("Like rate", "Low engagement per view goes with low-value signals."),
    "comment_rate": ("Comment rate", "Few comments per view goes with low-value signals."),
    "n_tags": ("Number of tags", "-"),
    "music_track": ("Videos carry a licensed music track", "Music channels need original or properly licensed tracks."),
}
for k in ("compilation", "top_n", "best_review", "facts", "story", "reddit", "ai", "music", "sleep_relax", "kids", "gaming", "movie",
          "news", "motivation", "religion", "horror", "satisfying", "reaction", "clips", "history", "finance", "health", "tutorial",
          "vlog", "prank", "cars", "sports"):
    TEXT["kw_" + k] = (f"Niche: {k.replace('_', ' ')} titles", "This niche is heavily hit; the format inside it has to be clearly original.")


def describe(name):
    if name in TEXT:
        return TEXT[name]
    if name.startswith("text_pc"):
        return ("What the channel's titles are about (topic mix)", "The topic mix resembles channels that lost monetization.")
    if name.startswith("clip_pc"):
        return ("What the thumbnails look like (overall style)", "The thumbnail style resembles channels that lost monetization.")
    if name.startswith("cat_"):
        return (f"YouTube category: {name[4:].replace('_', ' ')}", "-")
    if name.startswith("lang_"):
        return (f"Language: {name[5:]}", "-")
    return (name.replace("_", " "), "-")
