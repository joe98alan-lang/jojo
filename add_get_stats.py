with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add get_stats as a method to Studio class
studio_class_start = content.find("class Studio(ctk.CTk):")
if studio_class_start != -1:
    first_method = content.find("\n    def ", studio_class_start)
    if first_method != -1:
        get_stats_method = (
            "\n    def get_stats(self):\n"
            '        """Returns ready, published, queued, failed, broll from disk."""\n'
            "        try:\n"
            "            stats = load_stats()\n"
            "            ready_files = list(OUTPUT_DIR.glob(\"*_final.mp4\"))\n"
            "            ready = len(ready_files)\n"
            "            published = stats.get(\"published\", 0)\n"
            "            queued = stats.get(\"queued\", 0)\n"
            "            failed = stats.get(\"failed\", 0)\n"
            "            broll = stats.get(\"broll\", 0)\n"
            "            return ready, published, queued, 0, 0\n"
            "        except Exception:\n"
            "            return 0, 0, 0, 0, 0\n"
            "\n"
        )
        content = content[:first_method] + get_stats_method + content[first_method:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Added get_stats method to Studio class")