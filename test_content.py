from content_gen import ContentGenerator

gen = ContentGenerator('Finance')
script = gen.generate_script('AI Agency')
print('Script generated:', len(script), 'lines')
for s in script:
    print(f'  {s["section"]}: {s["text"][:50]}... | KW: {s["keyword"]} | Tags: {s["keywords"]}')

print("\nMeta:", gen.generate_metadata("AI Agency"))