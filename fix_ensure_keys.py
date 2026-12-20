with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix _ensure_page to use internal page keys for v2_builder and old_builder dicts
# The name parameter is the internal page key (Make, Ideas, Channel, Grow, Crew, Settings)
# The display names are mapped in _show_page before calling _ensure_page

old_ensure_dict = '''                v2_builder = {"Create": self._build_create_v2,
                              "Topics": self._build_ideas_v2,
                              "Library": self._build_channel_v2,
                              "Growth": self._build_growth_v2,
                              "Autopilot": self._build_crew_v2,
                              "Settings": self._build_settings_v2}.get(name)
                old_builder = {"Create": self._build_create,
                               "Topics": self._build_topics,
                               "Library": self._build_channel,
                               "Growth": self._build_growth,
                               "Autopilot": self._build_crewpage,
                               "Settings": lambda f: None}.get(name)'''

new_ensure_dict = '''                v2_builder = {"Make": self._build_create_v2,
                              "Ideas": self._build_ideas_v2,
                              "Channel": self._build_channel_v2,
                              "Grow": self._build_growth_v2,
                              "Crew": self._build_crew_v2,
                              "Settings": self._build_settings_v2}.get(name)
                old_builder = {"Make": self._build_create,
                               "Ideas": self._build_topics,
                               "Channel": self._build_channel,
                               "Grow": self._build_growth,
                               "Crew": self._build_crewpage,
                               "Settings": lambda f: None}.get(name)'''

with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace(old_ensure_dict, new_ensure_dict)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed _ensure_page dict keys")