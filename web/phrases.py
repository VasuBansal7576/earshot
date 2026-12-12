"""Verify each displayed answer against the first LibriSpeech utterance in its scene."""
import hashlib
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
PROMPTS=[
    ('How often has the speaker done it?', 'But I have occasionally done the same thing at other times.'),
    ('What story is being told?', 'And so the story of Mormonism runs on.'),
    ('Where did he put his hand?', 'He had his hand upon Lake’s shoulder.'),
    ('How often did it happen?', 'This happened every year.'),
    ('What will they wear this afternoon?', 'We’ll come in here this afternoon with old clothes on…'),
    ('What kind of wheel do you hear?', 'Several clothes horses, a pillion, a spinning wheel…'),
    ('Where is he returning?', 'In his return to the camp…'),
    ('What choice does the speaker offer?', 'So choose for yourself, to make a rush or tarry here.'),
    ('Who is being asked about the farm?', 'What of the farm, Olaf?'),
    ('How long has the speaker been ready?', 'I’ve been ready to go anywhere for six months.'),
    ('Which two subjects did they argue about?', 'We used to dispute about politics and religion.'),
    ('Which two actions does the voice describe?', 'To burn without ceasing, to fly…'),
    ('Whose errors did she remember?', 'Mindful, however, of her own errors and misfortunes…'),
    ('When does the speaker say to stop?', 'We’ve tortured each other enough for tonight.'),
    ('How soon can they send for him?', 'For if he’s anywhere on the farm, we can send for him in a minute.'),
    ('Which group was present?', 'All the territorial dignitaries were present.'),
    ('Which metal is most common?', 'Gold is the most common metal…'),
    ('What does the speaker call it?', '“It is a duty,” said I.'),
    ('What did the speaker seem to lose?', 'I love thee with a love I seemed to lose…'),
    ('How had she slept?', 'Well, she was better, though she had had a bad night.'),
    ('Which color is popular in the city?', 'At the Emerald City where our Princess Ozma lives, green is the popular color.'),
    ('What comes right after the rock?', 'If a rock, or a rivulet, or a bit of earth…'),
    ('When did the group meet?', 'On Saturday mornings, when the sodality met…'),
    ('Where did she pour the liquid?', 'She poured into the dish a quantity from each of these bottles.'),
    ('What is she pointing to?', 'Said she, pointing to the playthings.'),
    ('Who could afford it?', 'But Philip did afford it.'),
    ('Who says “Quite satisfied”?', '“Quite satisfied,” said Eva.'),
    ('What is the speaker glad to get done?', 'Oh, but I’m glad to get this place mowed.'),
    ('Which two words describe how he looked?', 'He gazed about, perplexed, astonished.'),
    ('How many years has it been?', 'She has been dead these twenty years.')
]

# The first entry occurs in the source phrase. Neither alternative does.
# The client shuffles these before each question, independently of the audio.
CHOICES=[
    ('Occasionally','Usually','Rarely'),
    ('Mormonism','Modernism','Monasticism'),
    ('Shoulder','Forehead','Elbow'),
    ('Every year','Every week','Every day'),
    ('Old clothes','White clothes','Warm clothes'),
    ('Spinning wheel','Steering wheel','Grinding wheel'),
    ('The camp','The town','The ship'),
    ('Make a rush or tarry','Take a rest or hurry','Make a dash or hide'),
    ('Olaf','Oscar','Olive'),
    ('Six months','Six weeks','Six days'),
    ('Politics and religion','Politics and tradition','Science and religion'),
    ('To burn, to fly','To turn, to hide','To learn, to try'),
    ('Her own','Her father’s','Her friend’s'),
    ('Tonight','Tomorrow','Today'),
    ('In a minute','In a moment','In an hour'),
    ('Dignitaries','Missionaries','Secretaries'),
    ('Gold','Silver','Lead'),
    ('A duty','A pity','A beauty'),
    ('Love','Hope','Time'),
    ('A bad night','A good night','A short nap'),
    ('Green','Blue','Red'),
    ('A rivulet','A river','A ripple'),
    ('Saturday mornings','Sunday mornings','Saturday evenings'),
    ('The dish','The sink','The bowl'),
    ('Playthings','Paintings','Plantings'),
    ('Philip','Felix','Phineas'),
    ('Eva','Ada','Edith'),
    ('Mowed','Sold','Sown'),
    ('Perplexed, astonished','Perplexed, embarrassed','Distressed, astonished'),
    ('Twenty years','Twelve years','Thirty years')
]


def words(s):
    return re.findall("[A-Z']+",s.upper().replace("’","'"))


def main():
    matches=[]
    assert len(PROMPTS)==len(CHOICES)==30
    for i,(question,phrase) in enumerate(PROMPTS):
        scene=next((ROOT/'world/out/eval').glob(f'scene_{i:04}_*'))
        stem=next(s for s in json.loads((scene/'scene.json').read_text())['sources'] if s['id']=='target_speech')
        source=ROOT/'world'/stem['source_info']['files'][0]
        line=next(x for x in next(source.parent.glob('*.trans.txt')).read_text().splitlines() if x.startswith(source.stem+' '))
        text=words(line.split(' ',1)[1])
        assert text[:len(words(phrase))]==words(phrase),(i,text,phrase)
        key, *other = CHOICES[i]
        tokens=words(phrase)
        def present(choice):
            remaining=iter(tokens)
            return all(w in remaining for w in words(choice))
        assert present(key) and not any(map(present,other)),(i,phrase,key,other)
        matches.append(dict(scene=scene.name,question=question,phrase=phrase,answer=key,utterance=source.stem,
                            speaker=stem['source_info']['speaker_name'],onset_s=stem['onset_s'],
                            dry_sha256=hashlib.sha256((scene/'stems/target_speech_dry.wav').read_bytes()).hexdigest()))
    (ROOT/'docs/evidence/field/phrases.json').write_text(json.dumps(matches,ensure_ascii=False,indent=2)+'\n')
    (ROOT/'site/listen/phrases.js').write_text(
        'const prompts = '+json.dumps(PROMPTS,ensure_ascii=False,indent=1)+';\n'
        'const choices = '+json.dumps(CHOICES,ensure_ascii=False,indent=1)+';\n')
    print('Verified 30 phrase openings against their source transcripts.')


if __name__=='__main__':
    main()
