import random
import re
from typing import List, Dict

SCRIPT_TEMPLATES = {
    "finance": {
        "ai_agency": {
            "hook": [
                "Nobody's getting rich from AI prompts. But boring little businesses are quietly paying five grand a month for AI systems.",
                "Making money with AI has a quiet version: tiny robots for plumbers, live in 2 weeks.",
                "Prompts pay pennies. A local business pays $5,000 a month for what is behind them."
            ],
            "method": [
                "It's called the AI agency model, and it's three dead-simple steps.",
                "The whole model runs in 60 days, 3 steps, and no staff.",
                "I'll walk you through it in 60 seconds, step by step."
            ],
            "steps": [
                ("Step 1: find a boring business, think plumbers or lawyers, with a website from 2009.", "old outdated business website"),
                ("Step 2: build them a lead-catching machine with AI. One weekend of work, tops.", "fast coding screen"),
                ("Step 3: charge them every single month to keep it running. That's your retainer.", "payment notification smartphone"),
                ("Step 4: clone the whole thing for ten more businesses in the same niche. That's scale.", "business growth graph")
            ],
            "proof": [
                "A plumber's page from 2009 has no form, no chat and no way to catch a lead.",
                "Week 3 sends the first invoice, if week 1 sent the 10 messages.",
                "Do the math: 5 repeat clients means 5 invoices, not 5 new pitches."
            ],
            "cta": [
                "You're not selling AI. You're selling customers. Remember that and you'll never go broke.",
                "Stop building toys. Start selling outcomes. The window is wide open right now.",
                "Want my exact tools and templates? Comment SYSTEM and I'll send them over."
            ]
        },
        "digital_products": {
            "hook": [
                "Trading hours for dollars is the slowest game. A $27 template ships in one weekend.",
                "You don't need an audience. You need one painful problem and one simple fix.",
                "The creator economy isn't saturated. You're just building the wrong thing."
            ],
            "method": [
                "Four steps. One weekend each. Here's the whole framework.",
                "The launch order below ships a product in days instead of months.",
                "Zero followers? Perfect. This works better when nobody knows you yet."
            ],
            "steps": [
                ("Step 1: go where people complain. Reddit, comments, forums. Then steal their pain.", "research laptop screen"),
                ("Step 2: build the smallest fix possible. A template, a checklist, a mini course.", "building digital product"),
                ("Step 3: sell it for ten bucks before you build the real thing. Validate first.", "payment success screen"),
                ("Step 4: automate delivery, then pour traffic on a dead-simple landing page.", "analytics dashboard growth")
            ],
            "proof": [
                "Etsy charges 20 cents to list a template once, and the file never runs out.",
                "A 47-dollar spreadsheet answers one plumbing question and reprints itself forever.",
                "Build it once, sell it forever. Margins? Ninety-nine percent."
            ],
            "cta": [
                "One product. Built once. Sold forever. That's the whole game.",
                "Stop scrolling, start shipping. Your first dollar online changes everything.",
                "Want my validation checklist? Comment BUILD and it's yours."
            ]
        },
        "side_hustle": {
            "hook": [
                "You don't need a second job. You need two focused hours and a skill people already pay for.",
                "Your nine-to-five pays the bills. Your nine-to-eleven builds the exit.",
                "The best side hustle is the boring one you'll actually finish. 2 hours a night, 90 days."
            ],
            "method": [
                "It's called the Two-Hour Hustle: one offer, one channel, ninety days.",
                "Two focused hours a night, one offer, 90 days. That is the setup.",
                "No audience, no savings, no quitting your job. That's the whole point."
            ],
            "steps": [
                ("Step 1: pick one thing you're already decent at. Design, writing, spreadsheets, anything.", "person working laptop night"),
                ("Step 2: package it as one fixed-price offer. One page, one price, one buy button.", "pricing page laptop"),
                ("Step 3: get three paying humans before you build anything fancy. Friends don't count.", "first payment notification"),
                ("Step 4: raise the price every five clients and bank the difference.", "growing income chart")
            ],
            "proof": [
                "The whole build fits in evenings: one offer, 3 nights, no weekend lost.",
                "A resume edit is a 20-minute job, and every job board shows the demand.",
                "Three paying clients beat a thousand followers, because followers do not buy."
            ],
            "cta": [
                "Start tonight. Not Monday, not January. Tonight.",
                "Your job funds the dream. The hustle becomes the dream.",
                "Want my one-page offer template? Comment HUSTLE and it's yours."
            ]
        },
        "high_ticket_sales": {
            "hook": [
                "Closing five-thousand-dollar deals has nothing to do with charisma. It's a recipe.",
                "The wrong first question loses the sale before you pitch. Fix it.",
                "Amateurs convince. Closers diagnose. That one shift changes everything."
            ],
            "method": [
                "It's called the Gap Framework. Four steps, zero pressure, zero scripts.",
                "This exact call structure works for agencies, coaches, consultants, anyone.",
                "Forget pitching. Start diagnosing. That's the skill that prints money."
            ],
            "steps": [
                ("Step 1: discovery. Ask them what staying stuck is costing them. Then shut up and listen.", "deep conversation business"),
                ("Step 2: the gap. Paint the distance between where they are and where they wanna be.", "bridge gap visual metaphor"),
                ("Step 3: the bridge. Your offer is the only sane way across. Say it plainly.", "bridge construction metaphor"),
                ("Step 4: the commit. Ask, does this feel like the right next step? Never say buy now.", "handshake deal close")
            ],
            "proof": [
                "The framework is 4 questions, and 3 calls is enough to run them all.",
                "On call 2 the client names the gap themselves, and the pitch is over.",
                "Close rates jump from fifteen percent to forty when you stop selling and start guiding."
            ],
            "cta": [
                "Sales isn't personality. It's a skill. And skills can be learned.",
                "Stop chasing. Start attracting people who are already ready to buy.",
                "Want my call script? Comment CLOSE and I'll DM it to you."
            ]
        },
    },
    "business": {
        "saas_mvp": {
            "hook": [
                "You don't need a hundred grand and a dev team to launch software. You need a weekend.",
                "Ship a micro SaaS in 14 days without writing one line of code.",
                "The best software ideas aren't brilliant. They're boring problems, solved simply."
            ],
            "method": [
                "It's called Weekend SaaS. Validate, build, launch, sell. In that order.",
                "The same 4 steps fit in two weekends, whether you code or not.",
                "Forget venture capital. Own one hundred percent of something small that pays."
            ],
            "steps": [
                ("Step 1: find a workflow people hate. Spreadsheets, copy paste, manual exports.", "frustrated office worker"),
                ("Step 2: mock it up in Figma and get ten people to prepay. No prepay, no build.", "figma prototype design"),
                ("Step 3: build it in Bubble or FlutterFlow in seven days. Ruthless scope.", "no-code builder interface"),
                ("Step 4: launch to your waitlist, then message fifty perfect users every day.", "email outreach campaign")
            ],
            "proof": [
                "My little CRM plugin hit one K a month in month two. Fourteen customers.",
                "Dentist offices still book by phone in 2026, and that gap is the product.",
                "Small ceiling, profitable floor. That's the micro-SaaS sweet spot."
            ],
            "cta": [
                "Code is a liability. Distribution is the asset. Build less, sell more.",
                "Your first dollar online rewires your brain. Start this weekend.",
                "Want my no-code stack? Comment SAAS and I'll share the whole list."
            ]
        },
        "ecommerce": {
            "hook": [
                "Dropshipping isn't dead. Lazy dropshipping is. Here's the version that still prints.",
                "One product, one page, one ad: the smallest store worth building.",
                "A general store loses money on 200 products. A one-problem store pays on one."
            ],
            "method": [
                "The One-Product Store: one painful problem, one hero product, one funnel.",
                "This structure holds at 1 order or 40, because the page sells it.",
                "No brand, no inventory selfies, no fifty-product catalog."
            ],
            "steps": [
                ("Step 1: find a product people reorder. Consumables beat gadgets every time.", "unboxing skincare product"),
                ("Step 2: build a one-page store around the transformation, not the features.", "shopify store laptop"),
                ("Step 3: run twenty-dollar-a-day creative tests. Kill losers fast, feed winners.", "ad dashboard analytics"),
                ("Step 4: add email and SMS capture. Your list becomes free traffic forever.", "email marketing phone")
            ],
            "proof": [
                "My hero product did nine K in ninety days at a three-X margin.",
                "A student hit her first hundred orders selling posture straps. Posture straps!",
                "Repeat buyers are pure profit. That's why consumables win."
            ],
            "cta": [
                "One product, one page, one funnel. Start there.",
                "Stop scrolling stores. Start owning one.",
                "Want my product scorecard? Comment STORE and I'll send it."
            ]
        },
        "freelance": {
            "hook": [
                "Nobody cares about your portfolio. Clients buy certainty, and here's how you sell it.",
                "Zero reviews to a booked roster is a trust problem, not a talent problem.",
                "Freelancing isn't a skill game. It's a trust game. Play it right."
            ],
            "method": [
                "The Trust Stack: proof, process, and a stupidly clear offer.",
                "This exact sequence lands clients without begging or bidding wars.",
                "No followers needed. No agency needed. Just this."
            ],
            "steps": [
                ("Step 1: pick one painful, expensive problem and name it. Vagueness starves.", "freelancer desk setup"),
                ("Step 2: do two free micros that prove you can fix it. Tiny, fast, public.", "delivered project screen"),
                ("Step 3: send ten personal pitches a day. Personal beats clever.", "sending proposals laptop"),
                ("Step 4: turn every win into a testimonial, then raise your rate.", "five star review screen")
            ],
            "proof": [
                "My first retainer came from pitch number eleven. Eleven!",
                "A designer friend went from fifteen an hour to eighty in four months.",
                "Clients don't buy hours. They buy the feeling of safe hands."
            ],
            "cta": [
                "Send the first pitch today. Ugly counts.",
                "Your skills are inventory. This turns them into income.",
                "Want my pitch template? Comment CLIENTS and it's yours."
            ]
        }
    },
    "tech": {
        "ai_tools": {
            "hook": [
                "ChatGPT isn't the money. The money is what you build on top of it while everyone else chats.",
                "Nobody explains that the tool is free and the page wrapped around it is the product.",
                "The idea ChatGPT gives you is free and worth $0. Charging for what it outputs is the paid part."
            ],
            "method": [
                "The Wrapper Method: take a free AI model, wrap it in a painful workflow, charge monthly.",
                "This exact loop keeps earning after the work is done. Three parts, that's all.",
                "You won't train models. You'll sell outcomes models produce."
            ],
            "steps": [
                ("Step 1: pick a boring workflow that eats hours. Reports, listings, captions.", "ai chatbot screen"),
                ("Step 2: chain two free tools together so the output needs zero editing.", "automation workflow screen"),
                ("Step 3: sell the finished output, not the tool. Ten bucks a pop to start.", "payment notification smartphone"),
                ("Step 4: turn buyers into subscribers. One-time sales starve, subscriptions compound.", "recurring revenue dashboard")
            ],
            "proof": [
                "My little caption pack does hundreds a month. Made it in a weekend.",
                "Etsy shops write their own descriptions, and Etsy charges 20 cents to list one.",
                "The model is free. The packaging is the product."
            ],
            "cta": [
                "Don't compete with AI. Collect rent on top of it.",
                "Pick one workflow tonight. Wrap it tomorrow.",
                "Want my tool stack? Comment TOOLS and I'll send it."
            ]
        },
        "learn_coding": {
            "hook": [
                "You don't need a computer science degree. You need ninety days and one ugly portfolio.",
                "Fourteen months of one hour a night is a portfolio, and the portfolio is the interview.",
                "Tutorial hell is a choice. Here's the exit."
            ],
            "method": [
                "The Ninety-Day Build: one language, one project type, public every day.",
                "This exact path skips everything that doesn't get you hired.",
                "No bootcamp debt. No ten-hour study marathons."
            ],
            "steps": [
                ("Step 1: pick Python or JavaScript and ignore everything else for now.", "code editor screen"),
                ("Step 2: build one clone per week. Ugly is fine, finished is everything.", "building app project"),
                ("Step 3: post your progress daily. Your timeline becomes your resume.", "posting progress phone"),
                ("Step 4: apply to thirty junior gigs with proof, not promises.", "job offer email")
            ],
            "proof": [
                "Project 3 lands the first client, not project 30. Portfolio pitches.",
                "Ninety days of public builds out-argues any certificate.",
                "Employers buy proof of work. Tutorials aren't proof."
            ],
            "cta": [
                "Write your first line tonight. Momentum beats motivation.",
                "Ninety days from now you'll wish you started today.",
                "Want my day-by-day plan? Comment CODE and it's yours."
            ]
        }
    },
    "fitness": {
        "weight_loss": {
            "hook": [
                "Starving yourself is the mistake. Fat loss is a math problem, and most people do the math wrong.",
                "People keep every food they love and still lose the weight. Here's the actual system.",
                "Your diet isn't failing because you're weak. It's failing because it's built wrong."
            ],
            "method": [
                "It's called the Deficit Ladder. Four rungs, ninety days, no misery.",
                "This exact method beats every crash diet because you never feel punished.",
                "Eat more, move a little, track one number. That's the whole game."
            ],
            "steps": [
                ("Step 1: eat everything you normally eat for three days and write it down. No judgment.", "writing food diary"),
                ("Step 2: cut three hundred calories, not a thousand. Small cuts stick.", "healthy meal prep bowls"),
                ("Step 3: walk eight thousand steps daily. Walking melts more than weekend workouts.", "walking outdoors fitness"),
                ("Step 4: weigh in weekly, not daily. The trend is the truth.", "bathroom scale weigh in")
            ],
            "proof": [
                "Weight that comes off slowly is weight that has nowhere to go back to.",
                "The walking rung alone moves belt sizes without touching the gym.",
                "Slow loss is permanent loss. Fast loss always comes back with friends."
            ],
            "cta": [
                "Start the three-day food log tonight. Awareness first, diet second.",
                "You don't need willpower. You need a ladder.",
                "Want my deficit calculator? Comment LEAN and I'll send it."
            ]
        },
        "home_workout": {
            "hook": [
                "You don't need a gym for this home workout. Twenty minutes and a floor.",
                "This home workout builds visible muscle with 0 equipment, 4 moves.",
                "Gym memberships collect dust. Home workouts collect results."
            ],
            "method": [
                "The Twenty-Minute home workout Stack: push, pull, legs, core. Four moves, done.",
                "This exact home workout circuit hits everything with no weights and no excuses.",
                "Your living room is enough for this home workout. Consistency is the equipment."
            ],
            "steps": [
                ("Step 1: push-ups to near failure. Knees down counts. Ego doesn't.", "push up home workout"),
                ("Step 2: doorframe rows or backpack rows for your back. Ten slow reps.", "back exercise home"),
                ("Step 3: Bulgarian split squats on a chair. Your legs will hate you.", "squat home workout"),
                ("Step 4: a sixty-second plank to finish. Shake means it's working.", "plank core exercise")
            ],
            "proof": [
                "Ninety days of home workouts, no gym: visible shoulders, flat stomach.",
                "A student gained four kilos of muscle with home workouts in her dorm room.",
                "The best home workout is the one with zero commute."
            ],
            "cta": [
                "Do round one of this home workout today. Right now beats Monday.",
                "Twenty minutes. Floor. Go.",
                "Want the full home workout sheet? Comment STACK and it's yours."
            ]
        }
    },
    "motivation": {
        "discipline": {
            "hook": [
                "Motivation is a liar. It shows up late and leaves early. Discipline stays.",
                "You're not lazy. You're running on feelings instead of systems.",
                "Nobody great feels like it. They just start ugly, daily."
            ],
            "method": [
                "The Two-Minute Start: shrink the task until starting feels stupid to skip.",
                "This exact trick beats procrastination because it hijacks inertia.",
                "You don't need fire. You need friction removal."
            ],
            "steps": [
                ("Step 1: pick tomorrow's first task tonight. Decisions drain mornings.", "writing tomorrow plan night"),
                ("Step 2: start with two minutes only. Open the doc, lace the shoes.", "starting small task"),
                ("Step 3: track the streak on paper. Don't break the chain.", "calendar streak crosses"),
                ("Step 4: make quitting annoying. Lay out everything the night before.", "prepared gym clothes morning")
            ],
            "proof": [
                "A 2-minute start is what keeps a 90-day writing streak alive.",
                "A student went from chronic snoozer to 5AM runs in three weeks.",
                "Systems beat moods. Every single time."
            ],
            "cta": [
                "Pick your two minutes for tomorrow. Tonight.",
                "Feelings follow action, never the reverse.",
                "Want my streak tracker? Comment CHAIN and I'll send it."
            ]
        },
        "success_mindset": {
            "hook": [
                "Millionaires aren't smarter. They just run different mental software.",
                "Your income will never outgrow your identity. Here's the rewire.",
                "Poor thinking isn't about money. It's about the stories you repeat."
            ],
            "method": [
                "The Identity Upgrade: act like the person who already has it.",
                "This exact shift compounds harder than any tactic or trick.",
                "Beliefs drive behavior. Behavior drives bank accounts."
            ],
            "steps": [
                ("Step 1: write the identity in one sentence: someone who ships daily.", "journaling morning routine"),
                ("Step 2: keep one tiny promise to yourself daily. Trust compounds.", "keeping promises checklist"),
                ("Step 3: audit your inputs. Unfollow everything that makes you feel small.", "phone detox minimal"),
                ("Step 4: sit with bigger thinkers weekly. Rooms rewire you.", "mastermind meeting people")
            ],
            "proof": [
                "Shipping daily for a year teaches more than any course, and it costs one hour.",
                "Change the room and the numbers move. Nobody keeps a secret standard.",
                "You become the average of your inputs. Choose them."
            ],
            "cta": [
                "Write the sentence today. Read it tomorrow. Repeat.",
                "Upgrade the software, the results follow.",
                "Want my identity worksheet? Comment MINDSET and it's yours."
            ]
        }
    },
    "food": {
        "budget_cooking": {
            "hook": [
                "Eating well on a broke budget isn't luck. It's five cheap ingredients on repeat.",
                "Eat like royalty on forty bucks a week. Here's the grocery math.",
                "$6 takeout twice a week is $52 your budget and waistline both pay for."
            ],
            "method": [
                "The Five-Ingredient Rotation: rice, eggs, beans, frozen veg, one spice hero.",
                "This exact rotation feeds you for days at pocket change.",
                "Boring groceries, exciting savings."
            ],
            "steps": [
                ("Step 1: buy the boring base in bulk. Rice and beans are basically free.", "grocery shopping budget"),
                ("Step 2: one big Sunday cook-up. Ninety minutes feeds the whole week.", "meal prep containers"),
                ("Step 3: sauce rotation saves you. Same base, three different moods.", "sauces spices cooking"),
                ("Step 4: freeze half of everything. Future you says thanks.", "freezer meal containers")
            ],
            "proof": [
                "Forty bucks a week, and the food-money question disappears entirely.",
                "A student cut her food bill by sixty percent in month one.",
                "Cooking is a pay raise you give yourself."
            ],
            "cta": [
                "Cook one big batch this Sunday. That's the whole start.",
                "Cheap, tasty, repeatable. Pick all three.",
                "Want my forty-dollar grocery list? Comment GROCERY and it's yours."
            ]
        },
        "meal_prep": {
            "hook": [
                "Meal prep fails for one reason: Sunday chicken, rice, broccoli, despair.",
                "Five days of food people actually fight over. The secret isn't recipes.",
                "Bland prep is why you quit by Wednesday. Flavor prep is why this sticks."
            ],
            "method": [
                "The Flavor-First Prep: season like a restaurant, portion like an adult.",
                "This exact method makes day-five food taste like day-one food.",
                "Prep the components, not the meals. Assembly stays fresh."
            ],
            "steps": [
                ("Step 1: roast two sheet pans of veg with actual seasoning. Salt is free.", "roasting vegetables oven"),
                ("Step 2: cook grains in broth, not water. Instant restaurant upgrade.", "cooking rice pot"),
                ("Step 3: one protein, three sauces. Variety without extra cooking.", "meal prep protein bowls"),
                ("Step 4: glass containers, labeled. What you see is what you eat.", "labeled meal containers")
            ],
            "proof": [
                "Five days prepped in under two hours, zero sad desk lunches.",
                "A nurse friend finally stopped vending-machine dinners on nights.",
                "Good prep pays you back in time, money, and energy."
            ],
            "cta": [
                "Prep components this weekend, not meals. Wednesday-you eats well.",
                "Flavor first, everything else follows.",
                "Want my prep timetable? Comment PREP and I'll send it."
            ]
        }
    },
    "movies": {
        # Neutral viewing prompts only. A film title is not a receipt for a
        # production anecdote, box-office figure, award or career claim.
        # Specific movie facts belong in a researched draft with per-film
        # sources; these templates never manufacture them.
        "movie_facts": {
            "hook": [
                "{film}: a detail to watch for on your next viewing.",
                "{film}: pause here and look at the framing.",
                "A closer look at {film}, one scene at a time.",
            ],
            "method": [
                "Replay the scene and notice what {film} puts in the frame.",
                "Watch {film} for the light, sound and blocking in this moment.",
                "Follow what changes across the scene in {film}.",
            ],
            "steps": [
                ("Step 1: watch the {film} scene without pausing.", "movie theater screen"),
                ("Step 2: pause and describe what is visible in {film}.", "film projector closeup"),
                ("Step 3: notice how the shot is composed in {film}.", "cinema camera frame"),
                ("Step 4: rewatch {film} and decide what stands out to you.", "cinema audience watching"),
            ],
            "proof": [
                "The evidence is on screen: rewatch the moment in {film}.",
                "Compare your first and second viewing of {film}.",
                "Check the scene in {film} rather than taking a claim on trust.",
            ],
            "cta": [
                "What did you notice in {film}? Comment your observation.",
                "Save this viewing prompt for your next rewatch of {film}.",
                "Follow for more close looking at films.",
            ]
        },
        "movie_stories": {
            "hook": [
                "{film}: let's revisit the story, scene by scene.",
                "What makes a {film} scene stay with you?",
                "{film}: a story worth watching closely.",
            ],
            "method": [
                "Follow the choices and consequences in this {film} scene.",
                "Track what each {film} character wants in the moment.",
                "Watch how the {film} scene changes from beginning to end.",
            ],
            "steps": [
                ("Step 1: rewatch the {film} scene and note the setting.", "film set behind scenes"),
                ("Step 2: name what the {film} characters want.", "actors film scene"),
                ("Step 3: watch for the choice that changes the {film} moment.", "movie performance closeup"),
                ("Step 4: rewatch {film} and compare what you noticed.", "cinema screen night"),
            ],
            "proof": [
                "Replay the {film} scene and check each observation.",
                "Your own rewatch of {film} is the evidence.",
                "Different viewers may read the {film} scene differently.",
            ],
            "cta": [
                "Share your reading of this {film} scene.",
                "Comment which {film} moment you would revisit.",
                "Follow for more film conversations.",
            ]
        }
    },
    "stories": {
        # Storytelling niches (scary/myths): mood-first, fact-free. NO
        # invented names, dates, or numbers — specifics come from AI drafts
        # (entity alarm watching) or not at all. {tale} restates the topic
        # (like {film} for movies) so templates DEPLOY instead of falling
        # back to money-flavored universal (proven: empty-house fell back).
        "scary": {
            "hook": [
                "This {tale} story gets under your skin. Lights down.",
                "Nobody who heard the {tale} story slept right that night.",
                "The {tale} place has been empty for years. Nobody stays past dark.",
            ],
            "method": [
                "Three beats of {tale}: the quiet, the wrong detail, the silence.",
                "Every {tale} telling works the same way. Listen for the turn.",
                "The {tale} fear builds slow, then lands all at once.",
            ],
            "steps": [
                ("Step 1: the {tale} quiet. Everything ordinary, almost boring.", "dark hallway night"),
                ("Step 2: the wrong {tale} detail. One thing that should not be there.", "flickering light corridor"),
                ("Step 3: the {tale} turn. What you feared was the safe part.", "shadow figure doorway"),
                ("Step 4: the {tale} silence. No ending, just the echo.", "empty room moonlight"),
            ],
            "proof": [
                "The {tale} story gets retold every campfire season.",
                "Ask around. Someone swears the {tale} tale is true.",
                "{tale} stories like this outlive every blockbuster.",
            ],
            "cta": [
                "Sleep well. Follow for tomorrow's {tale} nightmare.",
                "Know a scarier {tale}? Comment it and I'll tell it.",
                "Send this {tale} chill to someone alone right now.",
            ],
        },
        "myths": {
            "hook": [
                "The {tale} warning every culture somehow shares.",
                "Older than any book you own: the {tale} telling.",
                "They carved the {tale} warning in stone. We forgot anyway.",
            ],
            "method": [
                "Three {tale} threads: the world before, the breaking, the price.",
                "{tale} myths are warnings wearing beautiful clothes.",
                "Follow the {tale} pattern and you'll see it everywhere.",
            ],
            "steps": [
                ("Step 1: the {tale} world before. Golden, simple, complete.", "ancient temple sunrise"),
                ("Step 2: the {tale} breaking. One choice unmakes everything.", "storm over ruins"),
                ("Step 3: the {tale} price. Always higher than it looked.", "deserted stone statues"),
                ("Step 4: the {tale} echo. We still pay it, differently.", "museum artifacts dark"),
            ],
            "proof": [
                "The {tale} telling crossed every continent.",
                "The {tale} pattern repeats in stories you already love.",
                "{tale} myths survive because they keep happening.",
            ],
            "cta": [
                "One {tale} legend every day. Follow for tomorrow's.",
                "Which {tale} should I tell next? Comment it.",
                "Share this {tale} with someone who loves old stories.",
            ],
        },
    },
    "auto": {
        "buyused": {
            "hook": [
                "The odometer is the least useful number on that car.",
                "Three hundred dollars of damage was hiding in a five-minute cold start.",
                "The listing said one owner. The service book said otherwise."
            ],
            "method": [
                "Five checks, in this order, before you hand over any money.",
                "Here is the walk-around that catches what the photos cannot.",
                "Take ten minutes. Each of these has a price attached."
            ],
            "steps": [
                ("Step 1: cold start. No warming, no revving, listen for the rattle.", "car engine cold start workshop"),
                ("Step 2: the tyre date code, not the tread. Old rubber is a new cost.", "tyre sidewall date code"),
                ("Step 3: drive it over one speed bump, then brake once, hard, in an empty lot.", "car braking test empty lot"),
                ("Step 4: read the service entries against the mileage, year by year.", "car service book pages")
            ],
            "proof": [
                "A replacement clutch costs more than the discount you negotiated.",
                "Two tyres and an alignment: that is the price of skipping step two.",
                "The book is stamped every nine thousand kilometres or the car was worked in secret."
            ],
            "cta": [
                "Which check did you skip last time? Comment it.",
                "Follow for one car truth a day.",
                "Sending this to a friend buying a car saves them real money."
            ]
        },
        "maintain": {
            "hook": [
                "The warning light is not the problem. It is the receipt.",
                "This one fluid costs eight dollars and protects an eight-thousand-dollar part.",
                "Mechanics call it the cheap fix. Almost nobody does it on time."
            ],
            "method": [
                "Three intervals, written down, that decide what the car costs you.",
                "Here is the maintenance order, cheapest first.",
                "Do these in the driveway; the garage charges for the same ten minutes."
            ],
            "steps": [
                ("Step 1: check the oil when the engine is cold and level.", "checking engine oil driveway"),
                ("Step 2: look at the coolant colour, not just the level.", "coolant reservoir engine"),
                ("Step 3: test the brake fluid moisture with a five-dollar meter.", "brake fluid tester pen"),
                ("Step 4: write the date on the part you replace, in marker.", "notebook car maintenance list")
            ],
            "proof": [
                "A neglected coolant change warps the head. The gasket is not the expensive part.",
                "Brake fluid absorbs water every year, and water is what eats the lines.",
                "A written service schedule beats a remembered one on cost.",
            ],
            "cta": [
                "What does your car need this month? Comment the sound it makes.",
                "Follow for tomorrow's car fix.",
                "The next one takes two minutes and saves a tow truck."
            ]
        },
    },
    "travel": {
        "cheap": {
            "hook": [
                "She flew to three countries for the price of one ticket, and never left the terminal early.",
                "The cheapest week of the year is the one everyone avoids.",
                "The hotel is not where the money goes. Look at the first hour after landing."
            ],
            "method": [
                "Four levers move the price, and only one of them is the flight.",
                "Here is the booking order, in the sequence that actually saves.",
                "Two decisions before you search, and the third is the day."
            ],
            "steps": [
                ("Step 1: pick the season nobody wants. Shoulder months, same weather, half the beds.", "empty beach offseason"),
                ("Step 2: book the ground cost first: transit, bags, one SIM.", "airport train ticket city"),
                ("Step 3: sleep where the transport is, not where the view is.", "budget hostel bunk bed"),
                ("Step 4: spend on one meal a day and cook the rest.", "local market groceries street")
            ],
            "proof": [
                "Compare the same room two weeks apart. The school calendar moves the price.",
                "Add up a five-day trip line by line. The first taxi is rarely the smallest.",
                "Store one bag and the cheaper bed usually pays for the locker."
            ],
            "cta": [
                "Where would you go for three hundred dollars? Comment it.",
                "Follow for one travel rule a day.",
                "Send this to the friend who always says flights are too expensive."
            ]
        },
        "firstfly": {
            "hook": [
                "The gate changes twice. Almost nobody reads the second screen.",
                "Your bag is not lost. It was left behind for a reason you can control.",
                "First flight mistakes are not about flying. They are about the ninety minutes before."
            ],
            "method": [
                "Five checkpoints from the door to the seat, in order.",
                "Here is the timeline, backwards from takeoff.",
                "Two minutes at each of these saves an hour at the last one."
            ],
            "steps": [
                ("Step 1: photo of every document and the bag, before you leave home.", "passport phone photo travel"),
                ("Step 2: check the gate on two screens, not one.", "airport departure board"),
                ("Step 3: liquids out, laptop out, before the queue, not in it.", "airport security tray"),
                ("Step 4: at the connection, find the next gate before the bathroom.", "airport terminal walking signs")
            ],
            "proof": [
                "Most bags go missing at the transfer. That is the leg to plan.",
                "The door closes before the printed boarding time. Read both.",
                "Ask who got rebooked. It is nearly always the second leg."
            ],
            "cta": [
                "What is the scariest part of flying for you? Comment it.",
                "Follow for tomorrow's airport rule.",
                "The window seat trick is in the next one."
            ]
        },
    },
    "psychology": {
        "memory": {
            "hook": [
                "You do not forget names because you have a bad memory. You forget because you never stored it.",
                "Reading the same page four times feels like learning. It is not.",
                "The trick that doubles recall takes ten seconds and looks like doing nothing."
            ],
            "method": [
                "Three moves, in the order the brain actually needs them.",
                "Here is the encoding sequence, and why rereading breaks it.",
                "One test, one pause, one picture. That is the whole method."
            ],
            "steps": [
                ("Step 1: say the new name out loud and attach it to something you own.", "person remembering name face"),
                ("Step 2: close the book and write what you remember. The strain is the learning.", "closed book recall notes"),
                ("Step 3: wait a night, then test again. Spacing beats length.", "morning notebook coffee"),
                ("Step 4: teach it to someone who has never heard it.", "two people talking explaining")
            ],
            "proof": [
                "Compare a recall test with a reread, a week later. That comparison is the proof.",
                "The forgetting is steepest in the first day, which is why the second test is free.",
                "A name repeated in the first ten seconds is the difference between recall and apology."
            ],
            "cta": [
                "What do you keep forgetting? Comment it and the next one is yours.",
                "Follow for one mind mechanic a day.",
                "Try step two tonight and tell me tomorrow."
            ]
        },
        "habits": {
            "hook": [
                "You do not lack discipline. You have a two-hour window and you spend it on decisions.",
                "The habit that sticks is embarrassingly small. That is the mechanism.",
                "People quit at day four because the plan was sized for day forty."
            ],
            "method": [
                "Three levers: cue, size, and the record. In that order.",
                "Here is the build, from one rep to an automatic.",
                "Two rules, one written down, and no motivation required."
            ],
            "steps": [
                ("Step 1: attach the new thing to a thing you already never miss.", "coffee mug morning routine"),
                ("Step 2: shrink it until failing is impossible. One minute counts.", "tiny habit checklist tick"),
                ("Step 3: mark the day on paper where you will see it.", "calendar habit streak marks"),
                ("Step 4: when the streak breaks, restart at the smallest size the same day.", "person starting again notebook")
            ],
            "proof": [
                "Anchor a habit to something you already never miss, then count the weeks.",
                "Mark the days where you can see them. An unmarked streak ends quietly.",
                "The relapse cost is not the missed day. It is the decision to wait for Monday."
            ],
            "cta": [
                "Name the habit you cannot keep. I will size it in the next Short.",
                "Follow for tomorrow's rule.",
                "Write the cue down. That is the part people skip."
            ]
        },
    },
    "history": {
        "daily": {
            "hook": [
                "Romans had apartments, noise complaints and a rent law. It was not a golden age; it was a city.",
                "In this year, most people woke up, worked, and never saw a coin with the king's face.",
                "The medieval workday ended when the bells rang, and the bells rang for a reason."
            ],
            "method": [
                "Four facts about one ordinary day, from what survives in writing.",
                "Here is the day as it actually ran, morning to dark.",
                "Not kings: wages, walls, and what a meal cost."
            ],
            "steps": [
                ("Step 1: the rent. A city worker paid a measurable share of a day's wage for a room.", "ancient city street ruins"),
                ("Step 2: the work. Trades, tools and hours recorded by the guild or the estate.", "blacksmith forge workshop"),
                ("Step 3: the food. What the market sold, priced against the wage.", "old market vegetables stall"),
                ("Step 4: the record. Who wrote it down, and who could not read it.", "ancient manuscript writing")
            ],
            "proof": [
                "The surviving rent contracts name both the sum and the landlord.",
                "Guild rules and their fines survive on paper. Read the fine, not the motto.",
                "Archaeologists found the kitchens, not just the palaces."
            ],
            "cta": [
                "Which year should be walked through next? Comment one.",
                "Follow for one ordinary day in history every day.",
                "The next one has a law about noisy neighbours."
            ]
        },
        "misread": {
            "hook": [
                "That famous quote was written two hundred years after the person died.",
                "The statue is not from that era. It is a copy of a copy.",
                "The story everyone repeats comes from one writer with one reason to say it."
            ],
            "method": [
                "Three questions that date a claim, in the order historians use.",
                "Here is how the story travelled from one page to your feed.",
                "Who wrote it, when, and who paid for it."
            ],
            "steps": [
                ("Step 1: find the earliest surviving copy, not the oldest named author.", "old manuscript archive shelves"),
                ("Step 2: ask what the writer wanted from their audience.", "scribe writing candle light"),
                ("Step 3: check whether anything physical agrees with the text.", "archaeological dig artifact"),
                ("Step 4: note what the claim replaced, and when.", "textbook correction page")
            ],
            "proof": [
                "Check the earliest printed copy of the quote. It is often not the original.",
                "Dates get revised by excavation. Labels update; screenshots do not.",
                "Two rival accounts of one event usually survive. Quote both."
            ],
            "cta": [
                "Name the historical fact you want checked. Next Short, sourced.",
                "Follow for history with the receipts.",
                "Send this to the person who quotes it."
            ]
        },
    },
    # ---- the wide lanes (owner, 2026-12-16): "any public figure, soccer
    # players, actors, films, history, fun facts, animals". A lane with no
    # template here falls back to SCRIPT_TEMPLATES["finance"] at 3789, which is
    # how a football video ends up selling an AI agency. ----
    "sports": {
        "legend": {
            "hook": [
                "He was told his body was wrong for the sport. He rewrote the position.",
                "Released as a teenager. A decade later the club that let him go paid to buy him back.",
                "The record everyone said was safe fell in a Tuesday match nobody watched."
            ],
            "method": [
                "Three things made the difference, and none of them were talent.",
                "Here is the path, in order, from the academy to the final whistle.",
                "Two seasons tell the entire change. Watch what happens in between."
            ],
            "steps": [
                ("Step 1: the club drops him. The file says he is too small, too slow, or too young.", "young footballer training alone"),
                ("Step 2: he changes the role instead of the body. New position, new drills.", "coach tactical whiteboard football"),
                ("Step 3: the boring years. Same routine, hundreds of times, no cameras.", "empty stadium training night"),
                ("Step 4: one match decides everything, and the record moves.", "football crowd celebration night")
            ],
            "proof": [
                "Open the match tape and count the runs off the ball. That is the number.",
                "The academy kept no tape of him. The senior squad kept his shirt.",
                "Watch the same clip twice: the movement starts before the pass."
            ],
            "cta": [
                "Name the player you think comes next. I will tell the story tomorrow.",
                "Follow for one football story every day.",
                "Send this to the friend who still argues about that final."
            ]
        },
        "transfer": {
            "hook": [
                "Nobody signed him because of the goal tally. They signed him for the other number.",
                "The fee looked crazy for one season. Then the second season started.",
                "A club paid a record fee for a player most fans could not name that week."
            ],
            "method": [
                "Three numbers explain the deal, and the goals are not one of them.",
                "The deal was decided before the medical. Here is the order it happened in.",
                "Read it as a business, not as a rumour."
            ],
            "steps": [
                ("Step 1: the scout writes one line about what the player does without the ball.", "football scout notebook stadium"),
                ("Step 2: the data team checks the running numbers, not the highlights.", "sports analytics screen charts"),
                ("Step 3: the selling club names a price the buyer already approved.", "football contract signing desk"),
                ("Step 4: the announcement lands on a day chosen for shirts, not for football.", "football jersey press conference")
            ],
            "proof": [
                "Look at where the ball was won, not where it was played. That is what was bought.",
                "The club sells the shirt before the first training session. Check the store.",
                "Two clubs can want the same number. The highlights are not it."
            ],
            "cta": [
                "Which deal was the real steal? Comment one name.",
                "Follow for tomorrow's transfer story.",
                "The next window has a bigger fee. Turn on notifications."
            ]
        },
    },
    "people": {
        "rise": {
            "hook": [
                "She was rejected by four studios in one month. The fifth said yes to a different person.",
                "He sold the car to pay for one month of rent. The rent month became the role.",
                "Nobody in that room knew her name. Two years later, they could not say anything else."
            ],
            "method": [
                "Three decisions, in order, that nobody applauds at the time.",
                "It was not luck. It was a sequence, and the sequence is short.",
                "Two years in four lines. Here is the climb."
            ],
            "steps": [
                ("Step 1: she says no to the version of the job that pays now and kills later.", "person writing list notebook"),
                ("Step 2: one skill is practised where nobody is watching, every single day.", "practice room mirror rehearsal"),
                ("Step 3: a small favour from someone with no reason to help.", "handshake meeting room"),
                ("Step 4: the door opens and she is already ready, which is the whole point.", "stage lights performer entrance")
            ],
            "proof": [
                "Count the yeses against the nos in any interview she gives. The ratio is the lesson.",
                "The role that made her name is rarely the last one she tried for.",
                "Ask where the rejection letters went. Most keepers keep them."
            ],
            "cta": [
                "Whose rise should be told next? Name them.",
                "Follow for one story about a person every day.",
                "Send this to someone two months from quitting."
            ]
        },
        "turn": {
            "hook": [
                "At the top he had everything and slept four hours. Then one diagnosis changed the schedule.",
                "The interview everyone remembers was the one that nearly did not happen.",
                "He was famous for the wrong reason for eleven years."
            ],
            "method": [
                "One decision split the story into before and after.",
                "Three lines explain the turn, and the last one is the expensive one.",
                "Watch what he gave up before what he gained."
            ],
            "steps": [
                ("Step 1: the machine that made him rich starts costing him something else.", "late night office alone"),
                ("Step 2: he writes down what he would do if nobody paid him.", "journal pen morning light"),
                ("Step 3: he says no to the biggest offer on the table.", "phone call turning away window"),
                ("Step 4: the new thing is smaller, quieter, and it is his.", "workshop hands craft morning")
            ],
            "proof": [
                "After the turn, the headlines change subject. Read a year of them.",
                "Say no to four projects in a year and the fifth is the one remembered.",
                "The company kept the office; he kept the hours."
            ],
            "cta": [
                "Was the trade worth it? Comment the number you would not sell.",
                "Follow for tomorrow's story.",
                "Who is the next person whose turn deserves telling?"
            ]
        },
    },
    "animals": {
        "survive": {
            "hook": [
                "It drinks water that would kill you. It eats what nothing else will touch.",
                "This animal survived the event that erased the dinosaurs, and it did it by being small.",
                "It has no bones in its neck and it still turns its head two hundred degrees."
            ],
            "method": [
                "Three adaptations, one problem: staying alive where nothing else could.",
                "Here is what the body does, in the order the wild demands it.",
                "Two facts explain the survival, and one of them is boring."
            ],
            "steps": [
                ("Step 1: the environment turns hostile. Heat, salt, cold, or no trees.", "dry cracked landscape desert"),
                ("Step 2: the body changes what it can afford to change.", "close up animal eye wild"),
                ("Step 3: behaviour fills the gap anatomy cannot.", "herd moving across plain"),
                ("Step 4: the survivors reproduce and the trick becomes normal.", "animal young nest care")
            ],
            "proof": [
                "The fossil record shows the same shift more than once, on more than one continent.",
                "Ask what the climate did and what the species kept. The answer is on screen.",
                "Measures like this get repeated. The second result is the one published."
            ],
            "cta": [
                "Which animal should be next? Comment one name.",
                "Follow for one survival story every day.",
                "Send this to the person who loves documentaries."
            ]
        },
        "senses": {
            "hook": [
                "It finds a mate across kilometres by smelling one molecule.",
                "You cannot see what it sees. Half of the sky is invisible to you and obvious to it.",
                "It navigates by a sense you do not have: the planet's magnetic field."
            ],
            "method": [
                "Three senses, none of them yours, all of them ordinary for this animal.",
                "Here is what the world looks like from inside that body.",
                "Two experiments prove the sense is real. Both are older than you think."
            ],
            "steps": [
                ("Step 1: the animal needs something no human sense can supply.", "bird flying open sky"),
                ("Step 2: an organ exists for exactly that need.", "microscope detail nature"),
                ("Step 3: science doubts it, then runs the test with a magnet, a cage, or a wall.", "laboratory experiment tank"),
                ("Step 4: the test is repeated and the animal still wins.", "field researcher binoculars")
            ],
            "proof": [
                "The classic test covers the eyes and the birds still arrive. Find that paper.",
                "Filter one wavelength and the behaviour changes. That is a test you can read.",
                "The organ was found in tissue years after the behaviour was doubted."
            ],
            "cta": [
                "Which sense would you want for a day? Comment it.",
                "Follow for tomorrow's animal fact.",
                "The next one hears with its feet. Turn on notifications."
            ]
        },
    },
    "facts": {
        "origin": {
            "hook": [
                "The thing you touch forty times a day was invented to solve a war problem.",
                "It was a failure for eleven years before anyone noticed what it was actually good at.",
                "You think this was designed. It was an accident that nobody had the courage to throw away."
            ],
            "method": [
                "Three moments turn the accident into the object.",
                "Here is the origin, in order, including the part the story leaves out.",
                "Two patents and one rejection explain everything."
            ],
            "steps": [
                ("Step 1: someone is trying to fix an entirely different problem.", "workbench tools lamp"),
                ("Step 2: the attempt fails and leaves something strange on the bench.", "laboratory glassware experiment"),
                ("Step 3: a second person sees the failure and asks a different question.", "notebook diagram analysis"),
                ("Step 4: the object is sold as something it was never meant to be.", "everyday object hands closeup")
            ],
            "proof": [
                "Read the original patent claims. The use that survived is usually not first.",
                "Early runs of a misfit product get returned. Check which run sold out.",
                "Museums label the prototype differently from the product. Read both."
            ],
            "cta": [
                "Name an object and I will tell where it came from tomorrow.",
                "Follow for one fact a day that survives the footnote.",
                "Send this to someone who thinks they know this story."
            ]
        },
        "numbers": {
            "hook": [
                "One figure here beats a count of every person who has ever lived. Check the sources.",
                "Six seconds of this habit and the water bill moves. Measure it at home.",
                "Count the items in one bag, then compare the figure with the night sky."
            ],
            "method": [
                "Three comparisons put the number where your hands can reach it.",
                "Here is the scale, built from things you already know.",
                "One calculation, two references, no rounding."
            ],
            "steps": [
                ("Step 1: take the number out of the article and into a room.", "chalkboard numbers maths"),
                ("Step 2: compare it with something you touched today.", "measuring cup kitchen"),
                ("Step 3: compare it with something measured by satellites.", "earth from space city lights"),
                ("Step 4: state the source of every figure used, out loud.", "open book reference table")
            ],
            "proof": [
                "Put a census figure next to a satellite count. Agreement is the proof.",
                "One measurement is a claim. Two labs at the same size is evidence.",
                "Find the record that lists the digit, not the round-up."
            ],
            "cta": [
                "Which number should be broken down next? Comment it.",
                "Follow for tomorrow's fact, with its source attached.",
                "The next one is inside your phone right now."
            ]
        },
    },
    "culture": {
        "peoples": {
            "hook": [
                "A calendar with thirteen months, and the tax year still follows it.",
                "This festival ends with a fast, and the fast is the point of the celebration.",
                "Three neighbours, three languages, one word every one of them borrows."
            ],
            "method": [
                "Four facts, each from a written source, in the order the year unfolds.",
                "Here is what the tradition is, where it is recorded, and what changed.",
                "One object explains the whole custom. Start there."
            ],
            "steps": [
                ("Step 1: the calendar sets the day, and the day sets everything else.", "old calendar parchment"),
                ("Step 2: the household prepares, and the preparation is documented.", "family kitchen traditional food"),
                ("Step 3: the community gathers, and the gathering has rules.", "crowd festival lanterns night"),
                ("Step 4: the tradition travels, and each stop changes one detail.", "map old trade routes")
            ],
            "proof": [
                "Name the oldest written record that mentions the day. Then read it.",
                "Ask for the market licence, not the legend. Paper outlives memory.",
                "Cross a border and the same rite changes recipe."
            ],
            "cta": [
                "Which tradition should be told next? Comment one name.",
                "Follow for one culture story a day, with its source.",
                "Send this to someone who grew up inside the tradition."
            ]
        },
        "invention": {
            "hook": [
                "The hospital, the hospital ward, and the word for it all came from one city.",
                "Algebra is a book title. The book was written in Baghdad and copied for six centuries.",
                "You are reading a numeral system that crossed three continents before it reached your keyboard."
            ],
            "method": [
                "Trace the idea yourself: the workshop, then the classroom, then the quote.",
                "Here is the chain of transmission, with a name at every link.",
                "One invention, four places, two hundred years."
            ],
            "steps": [
                ("Step 1: the question is asked in one language.", "ancient manuscript writing"),
                ("Step 2: the answer is written down and taught to students.", "old library scrolls study"),
                ("Step 3: the text is translated, and the translation loses and gains words.", "translation desk two scripts"),
                ("Step 4: the idea arrives in a schoolroom that no longer names its origin.", "modern classroom whiteboard")
            ],
            "proof": [
                "Find which libraries hold a copy. Agreement between them is the receipt.",
                "Trace the word to the translation that carried it. The date is the argument.",
                "Tables like these stayed in use for centuries. Look up the copy you have."
            ],
            "cta": [
                "Which invention's true route should be told next?",
                "Follow for one history-of-ideas Short a day.",
                "The next one is in the room you are sitting in."
            ]
        },
    },
}

# Shared across niches: money-making blueprints work in any niche's voice.
SCRIPT_TEMPLATES["finance"]["ai_tools"] = SCRIPT_TEMPLATES["tech"]["ai_tools"]
SCRIPT_TEMPLATES["business"]["side_hustle"] = SCRIPT_TEMPLATES["finance"]["side_hustle"]
SCRIPT_TEMPLATES["business"]["ai_tools"] = SCRIPT_TEMPLATES["tech"]["ai_tools"]

NICHE_KEYWORDS = {
    "finance": ["money", "income", "revenue", "profit", "scale", "client", "retainer", "lead", "conversion", "blueprint", "system", "framework", "agency", "automation", "leverage", "asset", "cashflow", "roi", "investment", "wealth"],
    "business": ["startup", "saas", "mvp", "validate", "launch", "customer", "product", "market", "growth", "scale", "bootstrap", "founder", "entrepreneur", "strategy", "execution", "traction", "revenue", "mrr", "arr", "churn"],
    "tech": ["ai", "automation", "api", "integration", "workflow", "no-code", "builder", "deployment", "infrastructure", "scalable", "architecture", "pipeline", "model", "training", "inference", "llm", "agent", "rag", "vector", "embedding"],
    "fitness": ["workout", "exercise", "diet", "weight", "muscle", "gym", "fat", "cardio", "protein", "calories", "training", "fitness", "health", "run", "yoga", "sleep", "habit", "body", "lean", "strength"],
    "motivation": ["motivation", "discipline", "mindset", "habit", "focus", "goals", "success", "morning", "procrastination", "confidence", "growth", "grit", "routine", "purpose", "mental", "winner", "dream", "believe", "fear", "action"],
    "food": ["recipe", "meal", "cook", "cooking", "food", "grocery", "budget", "kitchen", "eat", "dinner", "lunch", "prep", "healthy", "cheap", "tasty", "restaurant", "chef", "bake", "flavor", "nutrition"],
    "movies": ["movie", "film", "cinema", "hollywood", "actor", "actress", "director", "scene", "script", "oscar", "premiere", "stunt", "trivia", "behind", "ending", "classic", "blockbuster", "cast", "role", "fact"],
    "stories": ["story", "stories", "scary", "horror", "ghost", "haunted", "myth", "myths", "legend", "legends", "mystery", "unsolved", "ancient", "curse", "monster", "dark", "night", "tale", "folklore", "creepy"],
    # The wide lanes. NICHE_KEYWORDS is what the writer is allowed to sound
    # like: without an entry the generator falls back to the money vocabulary
    # (line 1233) and a football Short reads like a pitch deck.
    "auto": ["car", "engine", "brake", "oil", "tyre", "tire", "battery", "mileage", "repair", "workshop", "mechanic", "used", "warranty", "dashboard", "fuel", "servicing", "odometer", "transmission", "cost", "safe"],
    "travel": ["travel", "flight", "airport", "hotel", "visa", "baggage", "budget", "solo", "itinerary", "border", "passport", "train", "hostel", "beach", "city", "season", "currency", "tip", "route", "abroad"],
    "psychology": ["brain", "mind", "memory", "attention", "habit", "behaviour", "behavior", "focus", "stress", "sleep", "bias", "perception", "emotion", "learning", "motivation", "confidence", "anxiety", "decision", "cue", "routine"],
    "history": ["history", "ancient", "empire", "king", "queen", "war", "century", "ruins", "artifact", "archaeology", "civilization", "dynasty", "battle", "plague", "rome", "medieval", "pharaoh", "treaty", "archive", "forgotten"],
    "sports": ["match", "goal", "player", "team", "coach", "season", "final", "league", "transfer", "record", "stadium", "training", "injury", "tactic", "ball", "cup", "squad", "penalty", "fan", "title"],
    "people": ["life", "career", "role", "stage", "studio", "award", "interview", "debut", "fame", "cameback", "decision", "years", "rise", "record", "public", "icon", "legend", "work", "choice", "story"],
    "animals": ["animal", "species", "habitat", "predator", "prey", "migrate", "adapt", "survive", "wild", "ocean", "forest", "desert", "bird", "insect", "reptile", "mammal", "pack", "venom", "fossil", "sense"],
    "facts": ["fact", "origin", "invented", "accident", "patent", "number", "record", "measure", "source", "why", "really", "myth", "proof", "archive", "first", "oldest", "largest", "hidden", "everyday", "explained"],
    "culture": ["tradition", "festival", "language", "calendar", "custom", "heritage", "recipe", "craft", "community", "belief", "region", "history", "origin", "holiday", "music", "dress", "market", "scholar", "manuscript", "trade"],
}

# ---- what YouTube is told a video is ABOUT when the writer said nothing ----
# Measured 2026-12-16 on the one public video of the night: the API row came
# back with "tags": null. A search that cannot match a subject cannot place the
# video, and the metadata builder only runs on the lane that wrote it -- the
# parked-resume and late-upload lanes hand a bare title over. This is the same
# vocabulary the builder uses, hoisted to one place so the fallback and the
# primary lane can never disagree about what "finance" is tagged with.
MID_TAGS = {
    "finance": ["money blueprint", "make money online", "entrepreneurship",
                "side hustle", "passive income"],
    "business": ["business blueprint", "startup", "entrepreneurship",
                 "side hustle", "small business"],
    "tech": ["ai tools", "automation", "make money with ai",
             "side hustle", "future tech"],
    "fitness": ["fitness tips", "weight loss", "home workout",
                "health", "get in shape"],
    "motivation": ["motivation", "self improvement", "discipline",
                   "success mindset", "daily motivation"],
    "food": ["budget cooking", "meal prep", "recipes",
             "save money food", "easy meals"],
    "movies": ["movie facts", "did you know movies", "behind the scenes",
               "hollywood stories", "film trivia"],
    "stories": ["scary stories", "myths and legends", "horror stories",
                "mystery stories", "storytime"],
    "auto": ["car tips", "car maintenance", "used car buying",
             "driving tips", "car facts"],
    "travel": ["travel tips", "budget travel", "first time flying",
               "solo travel", "destinations"],
    "psychology": ["psychology facts", "how the brain works", "habits",
                   "memory tips", "self improvement"],
    "history": ["history facts", "ancient history", "lost civilizations",
                "historical mysteries", "on this day"],
    "sports": ["football stories", "soccer facts", "sports history",
               "transfer window", "athlete stories"],
    "people": ["biography", "celebrity stories", "rise to fame",
               "public figures", "life story"],
    "animals": ["animal facts", "wildlife", "nature documentary",
                "animal behaviour", "sea creatures"],
    "facts": ["fun facts", "did you know", "random facts",
              "everyday inventions", "explained"],
    "culture": ["culture facts", "world traditions", "history of ideas",
                "festivals around the world", "heritage"],
}


def dedupe_tags(items):
    """Lowercase-exact dedupe, order kept, blanks dropped. YouTube caps the
    whole list at 500 characters, so a repeat is not cosmetic: it is budget
    spent twice on the same search."""
    _seen, _out = set(), []
    for _t in items or []:
        _k = str(_t).strip().lower()
        if _k and _k not in _seen:
            _seen.add(_k)
            _out.append(str(_t).strip())
    return _out


# YouTube category ids: 2 Autos & Vehicles, 15 Pets & Animals, 17 Sports,
# 19 Travel & Events, 22 People & Blogs, 24 Entertainment, 26 Howto & Style,
# 27 Education, 28 Science & Tech. A fact lane filed under Education is what
# the algorithm ranks it against; a story filed under People & Blogs is filed
# under "nothing in particular". Module-level because the upload fallback
# needs the same table the metadata lane uses -- two copies drift, and the
# drift is invisible until a story ships as a vlog.
CATEGORY_BY_LANE = {"finance": "27", "business": "27", "tech": "28",
                    "fitness": "17", "motivation": "27", "food": "26",
                    "movies": "24", "stories": "24", "auto": "2",
                    "travel": "19", "psychology": "27", "history": "27",
                    "sports": "17", "people": "22", "animals": "15",
                    "facts": "27", "culture": "27"}


def display_title(text) -> str:
    """A shelf row, painted the way a person reads it.

    The rows on the diet shelf are scraped headlines, and a scraped headline
    carries the emoji the rival channel used to shout ("Garrett Reisman's scary
    story about seafloor [scream][squid]"). The title maker has refused emoji on
    this channel's own titles all along, but the SHELF showed them raw, so the
    front door of the studio displayed the worst typography on the machine. This
    strips the decorations and nothing else: the words are the scout's evidence
    and stay untouched.
    """
    try:
        _t = _TITLE_EMOJI_RX.sub(" ", str(text or ""))
    except Exception:  # noqa: BLE001
        _t = str(text or "")
    _t = " ".join(_t.split()).strip()
    # "Earning money with Ai !" is how the source wrote it, and the space
    # before the mark survives every scraper. Close it up on screen.
    _t = re.sub(r"\s+([!?.,;:])", r"\1", _t)
    return _t


def category_for(niche) -> str:
    """The lane's YouTube category, or "" when the lane is unknown. Never
    guesses: an unknown lane keeps whatever the caller was handed."""
    return CATEGORY_BY_LANE.get(str(niche or "").strip().lower(), "")


def _tag_supports(tag, evidence: str) -> bool:
    """Does this video's own text say the thing the tag claims?

    A tag is not decoration, it is a promise to the search index about what is
    in the video. Measured 2026-12-16 on the shipped Atlantis Short: the History
    lane's standing list put "ancient history", "lost civilizations" and
    "historical mysteries" on a video about a 1988 space-shuttle wing, because
    tags_for emitted every lane word whatever the video was. The account was
    11 days from a metadata-spam strike on other fields; irrelevant tags are the
    same offence with a smaller name.

    Matching is by word, with a prefix allowance so "history" answers
    "historical" and "civilizations" answers "civilization" -- without it the
    test demands the exact string and starves honest tags.
    """
    _ev = str(evidence or "").lower()
    if not _ev.strip():
        return True                     # nothing to judge against, so no veto
    _words = [w for w in re.findall(r"[a-z]{3,}", str(tag or "").lower())
              if w not in _TAG_STOP_WORDS]
    if not _words:
        return True
    _have = re.findall(r"[a-z]{3,}", _ev)
    for _w in _words:
        # Word-level, not substring-level: "sea" must not be answered by "season"
        # and "note" not by "nothing". The 5-char prefix still carries the
        # inflections -- "histor" answers "history"/"historical", "civiliz"
        # answers "civilization"/"civilizations".
        if _w in _have or any(_t[:5] == _w[:5] for _t in _have):
            continue
        return False
    return True


def tags_for(title, niche="", evidence=""):
    """Tags for a video whose metadata lane produced none. Niche words plus the
    distinctive words of the title itself -- a title is the one description of
    this video that was written about THIS video.

    `evidence` is the video's own text (title, description, the researched
    topic, the shelf it was written from). When it is supplied, a lane tag the
    video never mentions is dropped rather than uploaded as a claim."""
    _n = str(niche or "").strip().lower()
    _mid = MID_TAGS.get(_n, MID_TAGS["finance"])
    if str(evidence or "").strip():
        _mid = [t for t in _mid if _tag_supports(t, evidence)]
    _raw = re.findall(r"[A-Za-z][A-Za-z0-9'\-]{3,}", str(title or ""))
    _words = [w for w in _raw if w.lower() not in TOPIC_FILLER]
    # A bare verb is not a search. Measured 2026-12-16 on TVzZoRBNY9Q: the
    # metadata lane tagged nothing, this fallback ran on the title "Why the
    # Swing Stops Moving" and shipped the tags "Stops" and "Moving" -- two
    # words that describe no subject anybody types into a search box, spending
    # tag budget on the way a sentence is built. Keep a single word only when
    # it names something (a capital inside the title, or a word the lane
    # itself uses); otherwise the searchable unit is the PHRASE, so pair the
    # adjacent words ("swing stops", "stops moving") and let those carry it.
    # Title Case defeats the "capital inside the title means a name" test: in
    # "Why the Swing Stops Moving" every content word is capital. The words
    # that name a subject are nouns; the words that describe what a subject
    # does are verbs, and nobody searches a verb by itself. This list is the
    # frequent-verb class the titles of this channel actually use -- kept
    # short on purpose, because a wrong entry here loses a real tag.
    _verbs = {"stops", "stopping", "stopped", "moving", "moves", "moved",
              "running", "runs", "ran", "working", "works", "worked",
              "going", "goes", "went", "left", "leaves", "leaving", "gets",
              "getting", "got", "makes", "making", "made", "takes", "taking",
              "took", "gives", "giving", "gave", "sells", "selling", "sold",
              "pays", "paying", "earns", "earning", "starts", "starting",
              "ended", "ending", "fails", "failing", "failed", "wins",
              "winning", "changed", "changing", "changes", "happens",
              "happened", "happening", "grows", "growing", "grew", "lost",
              "losing", "found", "finding", "know", "known", "thought",
              "called", "called", "asked", "answered", "tried", "trying"}
    _keep = [w for w in _words
             if w.lower() not in _verbs
             and ((w[:1].isupper() and _raw.index(w) > 0)
                  or w.lower() in {m.lower() for m in _mid})]
    _pairs = []
    # A pair is a SEARCH PHRASE or it is nothing. Measured 2026-12-16 against the
    # live API on the shipped cat short (81qfxbT3Llo), whose tags came back
    # ["Animals","cats land","during fall","feet during","land feet","sea
    # creatures"]: the pair loop ran over a list that had already had its function
    # words removed, so it invented "feet during" out of "land on feet during
    # fall" -- words the title says three apart, glued into a term nobody types.
    # A pair now has to be adjacent in the video's own words AND carry no function
    # word, which is the shape of a query.
    _say = f"{title or ''} {evidence or ''}".lower()
    _closed = _TAG_STOP_WORDS | {"during", "until", "since", "while", "against",
                                 "between", "through", "over", "under", "into",
                                 "onto", "upon", "about", "before", "after",
                                 "than", "then", "both", "each", "few", "less",
                                 "least", "more", "most", "such", "every",
                                 "was", "were", "has", "had", "have", "not",
                                 "but", "all", "any", "will", "would", "could",
                                 "should", "may", "might", "must", "shall",
                                 "let", "via", "per", "own", "same", "other",
                                 "one", "two", "three", "very", "just", "too",
                                 "however", "although", "because", "instead",
                                 "actually", "something", "someone", "nothing"}
    _toks = re.findall(r"[A-Za-z][A-Za-z0-9'\-]{3,}", str(title or ""))
    for _a, _b in zip(_toks, _toks[1:]):
        _x, _y = _a.lower(), _b.lower()
        if _x in _closed or _y in _closed:
            continue
        _p = f"{_x} {_y}"
        if len(_p) <= 30 and re.search(rf"\b{re.escape(_x)}\s+{re.escape(_y)}\b",
                                       _say):
            _pairs.append(_p)
    _subj_words, _subj_pairs = [], []
    # What the lane cannot give, the video's own repeated words can. Measured
    # 2026-12-16 on the cat short with the lane list vetoed down to nothing: the
    # list came back TWO tags, and the words that would have filled it were sitting
    # in the evidence -- cat(35), cats(33), feet(20), righting(18), reflex(18).
    # "righting reflex" is a term a person actually types; the lane's "sea creatures"
    # is not, for this video. A word counts when this video says it four times, and
    # a pair counts when it says the pair three times, so the tag supply is made of
    # the subject's own weight rather than of a guess about taste.
    _cite = {"https", "http", "www", "org", "com", "net", "wikipedia", "wiki",
             "archive", "archiveorg", "original", "retrieved", "archived",
             "accessed", "published", "doi", "pmid", "nlm", "gov", "edu", "jpg",
             "png", "pdf", "img", "getty", "shutterstock"}
    if str(evidence or "").strip():
        from collections import Counter
        _ev_tok = [w for w in re.findall(r"[a-z][a-z0-9'\-]{2,}",
                                         str(evidence or "").lower())
                   if w not in _closed and w not in _verbs and w not in _cite]
        _ev_cnt = Counter(_ev_tok)
        for _w, _c in _ev_cnt.most_common(24):
            if _c < 4 or _w.rstrip("s") in {x.rstrip("s") for x in _subj_words}:
                continue
            _subj_words.append(_w)
            if len(_subj_words) >= 4:
                break
        _bg = Counter()
        for _a, _b in zip(_ev_tok, _ev_tok[1:]):
            if len(_a) + len(_b) + 1 <= 30:
                _bg[f"{_a} {_b}"] += 1
        for _p, _c in _bg.most_common(8):
            if _c >= 3:
                _subj_pairs.append(_p)
            if len(_subj_pairs) >= 2:
                break
    return dedupe_tags(([str(niche or "").strip()] if str(niche or "").strip()
                        else []) + _mid + _subj_pairs + _pairs + _subj_words
                       + _keep)


#: The metadata lane's tag answer, read back off the channel on 2026-12-16.
#: Sn_C7yvSUTU shipped "Name" and "subject" -- the prompt's own column headings,
#: copied into the answer and uploaded as search terms -- plus "Garrett" and
#: "Reisman" as two words nobody types alone, and a bare "Stories".
#: GkS8I6yBRIA shipped "from", "people", "million", "online", "earn", "home".
#: EEXoGVmq94I shipped no tags at all, and AguGumUoD4I / FI54zCWSCE8 shipped the
#: IDENTICAL thirteen, so the two videos compete with each other and neither can
#: be found by its own subject. Tags are the one ranking field that costs
#: nothing, and this channel has never screened them.
_TAG_RESIDUE = {"name", "subject", "topic", "tag", "tags", "keyword", "keywords",
                "title", "description", "category", "lane", "niche", "audience",
                "video", "videos", "short", "shorts", "idea", "ideas", "list",
                "none", "n/a", "na", "yes", "no", "etc", "more", "other",
                "answer", "answers", "question", "example", "examples", "result",
                "results", "step", "steps", "tip", "tips"}

#: A single word from this list spends tag budget on grammar. The PHRASE that
#: contains it ("make money online", "work from home") is what a searcher types,
#: and the phrase floor below is where it comes from.
_TAG_STOP_WORDS = {"a", "an", "the", "and", "or", "of", "for", "to", "in", "on",
                   "is", "are", "it", "its", "this", "that", "these", "those",
                   "with", "at", "as", "be", "been", "from", "by", "how", "why",
                   "what", "when", "where", "who", "can", "do", "does", "did",
                   "my", "your", "our", "their", "i", "you", "we", "they", "he",
                   "she", "me", "him", "them", "people", "person", "thing",
                   "things", "get", "gets", "got", "earn", "earning", "online",
                   "home", "million", "billion", "dollar", "dollars", "year",
                   "years", "day", "time", "new", "good", "great", "best", "top",
                   # The second class: a common English word that looks like a
                   # subject because the title capitalised it mid-sentence.
                   # Measured above -- the Wrapper Method video shipped "Free",
                   # Atlantis shipped "Comes". A searcher types the phrase
                   # ("3 free tools"), never the adjective alone.
                   "free", "cheap", "easy", "fast", "slow", "comes", "come",
                   "going", "gone", "here", "there", "today", "tonight", "night",
                   "morning", "week", "month", "life", "live", "world", "story",
                   "stories", "secret", "secrets", "reason", "reasons", "way",
                   "ways", "part", "end", "starts", "finish", "first", "last",
                   "next", "only", "still", "even", "much", "many", "another",
                   "something", "anything", "everything", "nothing", "really"}

#: YouTube's own limits, with margin: 30 characters per tag, 500 for the list.
TAG_MAX_CHARS = 30
TAG_BUDGET_CHARS = 480
TAG_MAX_COUNT = 15


def name_runs(title) -> list:
    """The consecutive-capital phrases inside a title: the words a person types.

    "Space Shuttle Atlantis Comes Home" names "Space Shuttle Atlantis"; "The
    eyeball Reisman met under the seafloor" names nothing (one capital flanked by
    lowercase, which is a sentence, not a phrase). Never guesses.
    """
    _toks = re.findall(r"[A-Za-z][A-Za-z0-9'\-]*", str(title or ""))
    _runs, _cur = [], []
    for _t in _toks:
        if _t[:1].isupper():
            _cur.append(_t)
        elif len(_cur) >= 2:
            _runs.append(" ".join(_cur))
            _cur = []
        else:
            _cur = []
    if len(_cur) >= 2:
        _runs.append(" ".join(_cur))
    return _runs


def subject_tags(title, limit: int = 2) -> list:
    """The searchable phrase a title names, cut to something a person types.

    A consecutive-capital run longer than three words is a Title-Cased sentence,
    not a name ("Side Hustle Ideas For Nurses With Flexible Hours"), so it is cut
    to three words and the article or preposition left hanging at either end is
    dropped: "side hustle ideas", "space shuttle atlantis".
    """
    _out = []
    for _run in name_runs(title)[:limit]:
        _w = _run.split()
        if len(_w) > 3:
            _w = _w[:3]
        while _w and _w[0].lower() in _TAG_STOP_WORDS:
            _w = _w[1:]
        while _w and _w[-1].lower() in _TAG_STOP_WORDS:
            _w = _w[:-1]
        _t = " ".join(_w)
        if len(_t) >= 3:
            _out.append(_t)
    return _out


def sanitize_tags(items, title="", niche="", evidence=""):
    """The tag list that is allowed to reach YouTube. Total: never raises.

    Three jobs, in this order: throw away what cannot be searched (instruction
    residue, bare grammar, emoji, a sentence posing as a tag), keep what the
    research lane chose, then floor the list with this video's OWN subject --
    the name phrase from the title and the lane vocabulary -- so no two videos
    on the channel can ship the same eleven words again. The screen runs over
    the floor too: `tags_for` lifts capitalised mid-title words as candidates,
    which is how "Comes" and "Free" reached a public video. Capped to the
    platform budget last, because a truncated tail is still a real tag.
    """
    def _screen(raw):
        if not isinstance(raw, str):
            return ""
        _t = re.sub(r"[^A-Za-z0-9 ,.&'!?:%$+\-]", " ", raw)
        _t = " ".join(_t.split()).strip(" ,.:;-'\"")
        if not _t or _t.lower() in _TAG_RESIDUE:
            return ""
        _w = _t.lower().split()
        if len(_w) == 1 and (_w[0] in _TAG_STOP_WORDS or len(_w[0]) <= 2):
            return ""
        # A PHRASE made only of residue is still residue. Probed 2026-12-17 on the
        # queued Auto ship: an upstream None reached the tag lane and "None None"
        # survived, because only the single word "none" was on the refuse list --
        # and "n/a" lost its slash to the screen above and came back as "n a".
        # YouTube indexes both as searchable tags for this video.
        if all(x in _TAG_RESIDUE or x in _TAG_STOP_WORDS or len(x) <= 2
               for x in _w):
            return ""
        if _t.lower() in ("n a", "not applicable", "no idea", "no results"):
            return ""
        if len(_w) > 6:
            _t = " ".join(_t.split()[:6])       # a sentence, cut to a phrase
        if len(_t) > TAG_MAX_CHARS:
            _cut = _t[:TAG_MAX_CHARS]
            _t = _cut.rsplit(" ", 1)[0] if " " in _cut else _cut
            _t = _t.strip(" ,.:;-'\"")
        return _t if len(_t) >= 3 and _t.lower() not in _TAG_RESIDUE else ""

    try:
        if isinstance(items, str):
            items = re.split(r"[,\n;]+", items)
        if not isinstance(items, (list, tuple)):
            items = []
        _kept = [_screen(x) for x in items]
        _kept = [x for x in _kept if x]
        _niche = str(niche or "").strip()
        _has_words = bool(re.search(r"[A-Za-z]{3}", str(title or "")))
        _subj = [_screen(r) for r in subject_tags(title)] if _has_words else []
        _subj = [x for x in _subj if x]
        # No title and no lane is not a video this table can describe; the
        # research tags the caller handed are all there is.
        _lane = [_screen(x) for x in
                 (tags_for(title or "", _niche, evidence or "")
                  if (_has_words or _niche) else [])]
        _lane = [x for x in _lane if x]
        _out = dedupe_tags(_subj + _kept + ([_screen(_niche)] if _niche else [])
                           + _lane)
        _final, _used = [], 0
        for _t in _out:
            _need = len(_t) + (1 if _final else 0)
            if len(_final) >= TAG_MAX_COUNT or _used + _need > TAG_BUDGET_CHARS:
                break
            _final.append(_t)
            _used += _need
        return _final
    except Exception:  # noqa: BLE001
        try:
            return dedupe_tags([_screen(x) for x in (items or [])
                                if isinstance(x, str)])[:TAG_MAX_COUNT]
        except Exception:  # noqa: BLE001
            return []


def hashtags_for(tags, limit=6):
    """Instagram hashtags from the SAME list YouTube was handed. Never raises.

    Same words, different shape. YouTube takes the phrase "righting reflex";
    Instagram reads a spaced phrase as two unrelated tags and a lowercase run-on
    as tag spam, so the reel needs #RightingReflex. Phrases come before single
    words because a two-word tag names a subject a person searches and a one-word
    tag names a category nobody does. Measured 2026-12-16: the shipped reels
    carried NO hashtag block at all, while the same video's YouTube side had a
    screened list sitting in its sidecar doing nothing for Instagram.
    """
    try:
        _multi, _single, _seen = [], [], set()
        for _t in (tags or []):
            _parts = [re.sub(r"[^A-Za-z0-9]", "", p)
                      for p in str(_t or "").strip().split()]
            _parts = [p for p in _parts if p]
            if not _parts:
                continue
            _camel = "".join(p[0].upper() + p[1:] for p in _parts)
            if not 4 <= len(_camel) <= 30 or _camel.lower() in _TAG_STOP_WORDS:
                continue
            if _camel.lower() in _seen:
                continue
            _seen.add(_camel.lower())
            (_multi if len(_parts) > 1 else _single).append("#" + _camel)
        return (_multi + _single)[:max(1, int(limit))]
    except Exception:  # noqa: BLE001
        return []


# ---- Universal topic adapter: ANY scouted topic becomes an on-topic script ----
TOPIC_FILLER = {"best", "top", "ideas", "idea", "guide", "how", "to", "for",
                "in", "on", "the", "a", "an", "2026", "2025", "2024", "new",
                "easy", "simple", "most", "ultimate", "with", "without",
                "and", "vs", "versus", "by", "using", "my",
                "are", "is", "good", "great", "real", "true",
                "side", "hustle", "hustles"}

AUDIENCE_IDEAS = [
    ({"medical", "student", "nurse", "doctor"}, [
        ("MCAT and board-exam tutoring over video calls.", "online tutoring session"),
        ("Pitch a scheduling service to 3 clinics drowning in no-shows.", "modern clinic reception"),
        ("Sell study notes and flashcard decks as $9 downloads.", "study notes laptop"),
        ("Drive patients near big hospitals: charge $20 per ride.", "hospital building exterior"),
    ]),
    ({"women", "mom", "mum"}, [
        ("Offer bookkeeping to 5 local shops at $200 per shop.", "home office laptop"),
        ("Selling printable planners and budget templates.", "planner design workspace"),
        ("Manage social pages for 2 small brands every weekend.", "smartphone social media"),
        ("Pack 20 subscription boxes in one micro niche monthly.", "packing subscription box"),
    ]),
    ({"canada", "uk", "australia", "pakistan", "india", "nigeria"}, [
        ("A service business priced in dollars, serving US clients remotely.", "video call remote work"),
        ("Flip 5 clearance finds on local marketplaces weekly.", "online marketplace phone"),
        ("Freelance video editing for creators in bigger markets.", "video editing timeline"),
        ("Write one niche newsletter with 2 local sponsors monthly.", "email newsletter laptop"),
    ]),
]
DEFAULT_IDEAS = [
    ("A weekend service: charge per job, keep every dollar.", "local service worker"),
    ("A fifteen-dollar digital template that sells while you sleep.", "digital product laptop"),
    ("Managing social pages for two local businesses.", "smartphone business"),
    ("Flipping one skill you already have into video-call clients.", "video call coaching"),
    ("A paid newsletter rounding up one niche weekly.", "email newsletter laptop"),
    ("Reselling clearance finds with better photos.", "online marketplace phone"),
    ("A 30-minute video audit service for small stores.", "video call review"),
    ("Renting out tools or gear you already own.", "tool rental garage"),
]

# Niche fallback ideas: DEFAULT_IDEAS is money-flavored (proven: morning
# routine rendered video-call clients + $15 templates). Non-money niches
# falling through to it drift off-niche while still passing coverage.
_BEAT_STOP = TOPIC_FILLER | {
    "about", "after", "again", "ahead", "alien", "among", "another", "around",
    "because", "before", "being", "below", "beyond", "carry", "close",
    "could", "doing", "done", "early", "enough", "first", "found", "fresh",
    "from", "going", "greater", "ground", "heard", "their", "there", "these",
    "those", "through", "under", "until", "usually", "where", "which", "while",
    "without", "world", "years", "still", "never", "always", "often",
}

# Two kinds of pool line. A PRESCRIPTION tells the viewer what to do
# ("Pack one bag for ten days and leave the shoes."); it can be read over any
# Short in the lane and nobody can disprove it. A STATEMENT narrates a life or a
# specimen ("The club dropped him at fifteen for being too small."), and one
# football pool serves every footballer the channel covers. Measured 2026-12-16:
# a Khabib short opened on that youth career this run never sourced, and an
# octopus short recited pigeon navigation ("the sensor that finds north sits in
# its beak"). Statements need a receipt; prescriptions do not.
_BEAT_PRONOUN_RX = re.compile(
    r"\b(?:he|him|his|she|her|hers|it|its|they|them|their|whose)\b", re.I)
_BEAT_AUX_RX = re.compile(r"\b(?:was|were|has|have|had|is|are)\b", re.I)
# Named past forms, not an "-ed" suffix rule: "no gym needed" and "watch it
# twice" are craft language and must not read as biography on their own. Four
# forms are deliberately absent -- read, hit, put, set -- because they are the
# same string as the command ("Read the last line out loud"), and a classifier
# that calls advice a claim starves the lane it is meant to protect.
_BEAT_PAST_RX = re.compile(
    r"\b(?:came|became|ran|kept|sold|went|began|made|took|held|laid|drawn"
    r"|written|found|gave|told|moved|broke|chose|rose|fell|left|sent"
    r"|built|won|lost|led|brought|caught|stood|turned|showed"
    r"|spent|sought|dropped|signed|released|booked|filmed|aired|debuted"
    r"|retired|founded|married|divorced|arrested|convicted|jailed|hired"
    r"|fired|sacked|crowned|appointed|executed|exiled|escaped|recorded"
    r"|announced|invented|discovered|defeated|promoted|relegated|banned"
    r"|starred|directed|produced|painted|wrote|opened|closed|died|born)\b",
    re.I)


def _beat_asserts(beat: str) -> bool:
    """True when this line claims something about a subject instead of telling
    the viewer what to do. A verb inside a "that/which/who" clause describes the
    tool being recommended, not a life, so the clause's pronoun and verb are
    read out first -- only the pair, so "the sensor that finds north sits in
    its beak" keeps the pronoun that makes it a statement."""
    try:
        _t = re.sub(r"\b(?:that|which|who)\s+\w+", " ",
                    str(beat or ""), flags=re.I)
        return bool(_BEAT_PRONOUN_RX.search(_t) or _BEAT_AUX_RX.search(_t)
                    or _BEAT_PAST_RX.search(_t))
    except Exception:  # noqa: BLE001
        return True


# Lanes whose every pool row is a statement about a subject rather than a
# prescription for the viewer. Sports, people, animals, facts, history and
# culture are the factual half of STORY_LANES; "stories" and "movies" are
# fiction, where the pool teaches craft and nothing can be untrue.
_FACTUAL_LANES = ("sports", "people", "animals", "facts", "history", "culture")


def _beat_supported(beat: str, topic: str, lane: str = "") -> bool:
    """May this lane beat be spoken about THIS topic?

    Only the factual lanes are policed, and they are policed completely. A
    money how-to's rows are procedure -- "name the price before the promise" is
    not a claim about the world -- so the tooth would only starve the lane. In
    sports, people, animals, facts, history and culture every row is a statement
    about somebody or something, whether it is phrased as one or not, so each
    must share two weight-bearing words with the pages this run actually read.
    Measured 2026-12-16 against four researched shelves: with the looser
    "only assertions" reading, the animals lane still kept "Block one wavelength
    and the behaviour stops." -- craft phrasing reporting a pigeon experiment --
    while the strict reading kept one row for the octopus and none for the
    footballer. What is lost is lane flavour, which is cheaper than a lie.

    Fail-closed by design: no cache, no reader, no research means no beat. The
    caller then synthesizes lines from the topic's own words, which is always
    true even when it is duller.
    """
    try:
        if str(lane or "").strip().lower() not in _FACTUAL_LANES:
            return True
        _words = {w for w in re.findall(r"[a-z]{5,}", str(beat or "").lower())
                  if w not in _BEAT_STOP}
        if len(_words) < 2:
            return False
        try:
            from quality_gate import _research_snapshot_text as _rst
            _snap = str(_rst(topic or "") or "")
        except Exception:  # noqa: BLE001
            _snap = ""
        if not _snap:
            try:
                import research_engine as _re_beat
                _snap = str(_re_beat.load_cached(topic or "") or "")
            except Exception:  # noqa: BLE001
                _snap = ""
        _hay = (f"{_snap} {topic or ''}").lower()
        _hit = sum(1 for w in _words if w in _hay)
        return _hit >= 2
    except Exception:  # noqa: BLE001
        return False


NICHE_FALLBACK_IDEAS = {
    "fitness": [
        ("Bodyweight basics done daily: push, squat, walk.", "bodyweight home workout"),
        ("A protein-first grocery list that kills cravings.", "protein groceries kitchen"),
        ("Eight thousand steps before lunch, every day.", "walking outdoors fitness"),
        ("A two-minute morning mobility flow.", "morning stretching routine"),
        ("A 10-minute evening stretch that fixes desk posture.", "evening stretching home"),
        ("Stair climbs: 5 floors, 3 rounds, no gym needed.", "stairs workout fitness"),
        ("One glass of water before every meal for 30 days.", "drinking water healthy"),
        ("A weekend hike that replaces one cheat meal.", "hiking trail outdoors"),
    ],
    "motivation": [
        ("A two-minute start rule that kills snoozing.", "sunrise alarm clock"),
        ("One written goal read aloud every morning.", "journaling morning routine"),
        ("Phone stays in another room until noon.", "phone detox minimal"),
        ("A five-minute evening review of tomorrow.", "evening planning desk"),
        ("A 10-minute walk with zero phone to clear the head.", "walking thinking morning"),
        ("Writing 3 gratitudes before touching the phone.", "gratitude journal morning"),
        ("One hard task first: eat the frog before noon.", "focused work desk"),
        ("A Sunday reset: plan the week in 20 minutes.", "weekly planning desk"),
    ],
    "food": [
        ("A five-ingredient dinner under ten dollars.", "cheap dinner cooking"),
        ("Sunday rice-and-beans prep for the week.", "meal prep containers"),
        ("One-pan breakfasts that reheat perfectly.", "one pan breakfast"),
        ("Frozen veg plus eggs: dinner in minutes.", "frozen vegetables cooking"),
        ("Overnight oats: 5 jars, 10 minutes, breakfast solved.", "overnight oats jars"),
        ("A lentil soup that costs pennies per bowl.", "lentil soup pot"),
        ("Banana pancakes: 2 ingredients, 5 minutes.", "banana pancakes pan"),
        ("Roast a tray of seasonal veg every Sunday.", "roasting vegetables oven"),
    ],
    "movies": [
        ("One scene study: watch it twice, steal the blocking.", "movie theater screen"),
        ("A storyboard breakdown of the opening shot.", "storyboard sketches wall"),
        ("The sound cue that makes the scare work.", "cinema speakers dark"),
        ("A practical-effects moment worth pausing.", "film set behind scenes"),
        ("The extra in the background telling the real story.", "cinema crowd watching"),
        ("A costume detail that reveals the ending early.", "movie costume closeup"),
        ("The one line of dialogue carrying the whole theme.", "film script pages"),
        ("A lighting trick that makes day look like night.", "film lighting set"),
    ],
    "tech": [
        ("One free AI tool replacing an hour of clicking.", "ai tools laptop screen"),
        ("A two-app automation that files itself.", "automation workflow screen"),
        ("A prompt template saved for daily reuse.", "prompt notes workspace"),
        ("A weekly backup that runs while you sleep.", "cloud backup dashboard"),
        ("A free password manager locking every account today.", "password security screen"),
        ("Phone automations that silence noise after 9pm.", "smartphone settings screen"),
        ("A notes system that finds anything in seconds.", "notes app workspace"),
        ("One shortcut saving 30 minutes every single day.", "keyboard shortcuts screen"),
    ],
    "stories": [
        ("A cold open that raises one question, never two.", "dark hallway night"),
        ("A detail that feels wrong before anything happens.", "flickering light corridor"),
        ("A turn halfway: the safe thing was the danger.", "shadow figure doorway"),
        ("An ending that echoes instead of explaining.", "empty room moonlight"),
        ("A rule the characters must never break.", "old book candle"),
        ("A sound that should not exist in that place.", "dark forest night"),
        ("A stranger who knows too much about you.", "foggy street lamp"),
        ("A message written where no hand could reach.", "abandoned room window"),
    ],
    # Wide lanes: the fallback is what renders when the topic search finds no
    # stock clips. Without these entries a football, lizard or dynasty Short
    # falls to DEFAULT_IDEAS -- office desks and laptop screens (proven in the
    # shift-17 footage audits).
    "auto": [
        ("Check the tyre date before you check the price.", "tyre tread closeup"),
        ("Cold start in ten seconds, no revving.", "car engine starting"),
        ("Read the oil colour, not the warning light.", "engine oil dipstick"),
        ("One test drive over a speed bump tells the truth.", "car suspension bump road"),
        ("Park under a lamp and photograph every panel.", "car inspection phone"),
        ("The service book matters more than the mileage.", "car paperwork documents"),
    ],
    "travel": [
        ("Pack one bag for ten days and leave the shoes.", "packing suitcase clothes"),
        ("Screenshot the address before you land.", "phone map offline travel"),
        ("Carry cash for the first taxi, not the last.", "airport currency exchange"),
        ("Book the night bus, wake up in a new city.", "night bus window city lights"),
        ("Eat where the menu has no English first page.", "local street food stall"),
        ("Leave a copy of your passport with someone.", "passport documents desk"),
    ],
    "psychology": [
        ("Two new items, one old item, put away nightly.", "tidying room shelves"),
        ("Name the feeling in three words to shrink it.", "person writing journal"),
        ("Study in five short blocks, not one long night.", "study desk timer lamp"),
        ("Recall before reread: close the book first.", "closed book memory test"),
        ("Walk ten minutes before the hard conversation.", "walking outdoors thinking"),
        ("Write tomorrow's first task tonight.", "evening notebook planning"),
    ],
    "history": [
        ("The road you use was laid before the country had a name.", "old stone road aerial"),
        ("Read the year the map was drawn, not the border.", "antique map desk"),
        ("Every ruin has a receipt: who paid for it.", "ancient ruins columns"),
        ("Count what the battle cost before you name a winner.", "old books library"),
        ("Find the ordinary person in the famous year.", "historical street market"),
        ("Museum labels cite; screenshots do not.", "museum display artifact"),
    ],
    "sports": [
        ("The club dropped him at fifteen for being too small.", "teen footballer training alone"),
        ("He changed the position, not the body.", "coach tactical whiteboard football"),
        ("Two winters of drills in an empty stadium.", "empty stadium floodlights training"),
        ("One Tuesday match moved the record.", "football match night crowd"),
        ("The fee that followed ran to nine figures.", "football contract signing desk"),
        ("The academy kept no tape of him at all.", "youth football archive photos"),
    ],
    "people": [
        ("Four studios turned her down in one month.", "casting waiting room chairs"),
        ("She sold the car to cover one month of rent.", "car keys on table flat"),
        ("The first version of the role went to someone else.", "theatre script on seat"),
        ("Six hundred auditions became four jobs.", "audition number hallway"),
        ("The year nobody booked her, she trained anyway.", "rehearsal room mirror night"),
        ("The interview that changed it was nearly cancelled.", "press conference microphones"),
    ],
    "animals": [
        ("It navigates by the planet's magnetic field.", "bird flying open sky"),
        ("The sensor that finds north sits in its beak.", "bird head closeup feathers"),
        ("Blindfolded, the birds still came home.", "bird release field research"),
        ("Block one wavelength and the behaviour stops.", "light spectrum experiment lab"),
        ("The receptor was found in tissue, decades later.", "microscope tissue sample"),
        ("Some of them hear the ground through their feet.", "spider leg sand macro"),
    ],
    "facts": [
        ("It was invented to solve a different problem.", "workbench tools lamp"),
        ("The first run came back as a failure.", "parcel return counter"),
        ("A second patent turned it into a household object.", "old patent blueprint"),
        ("The original use is still written on the filing.", "archive document magnifier"),
        ("Mass production began in one rented room.", "vintage factory line"),
        ("Nobody kept the inventor's name.", "old portrait photograph"),
    ],
    "culture": [
        ("The calendar counts thirteen months, not twelve.", "old calendar parchment"),
        ("The festival ends with a fast, not a feast.", "candles window evening"),
        ("Three neighbours share one borrowed word.", "handwriting different scripts"),
        ("The market licence is older than the town hall.", "old market square crowd"),
        ("The recipe travelled with the weavers.", "weaving loom hands"),
        ("Two regions keep the rite with different bread.", "traditional bread bakery"),
    ],
}


# Exhaustion synthesis: when every pool idea already shipped, invent novel
# steps from the topic's own core instead of rerunning shipped lines
# (proven: motivation fallback pool exhausted -> 0.86 twin abort). Core
# words sit inside the first 5 words so 6-grams stay topic-unique; digits
# keep specificity gates green. Never raises, never loops forever.
# Every detail variant stays at 5 words or fewer: no 6-gram can form
# entirely inside shared text (proven: identical tails twinned ACROSS
# topics at 1.0). The verb half always holds the topic core, so every
# head-side 6-gram is topic-unique. Detail picked by topic hash so
# different topics usually take different wordings too.
_SYNTH_VERBS = [
    ("Spend 20 minutes on",
     ["every day. Log one line.",
      "daily. Log one result.",
      "each morning. Log one win."]),
    ("Teach one tiny piece of",
     ["this week. Teach to remember.",
      "to anyone. Explaining cements it.",
      "today. Say it out loud."]),
    ("Reclaim one hour for",
     ["tonight. Guard it like rent.",
      "today. That hour pays back.",
      "this evening. Protect your time."]),
    ("Write down 3",
     ["wins nightly. Proof compounds.",
      "victories daily. Watch them stack.",
      "results nightly. Numbers talk."]),
    ("Find one person winning at",
     ["Copy one habit this week.",
      "Steal a single habit today.",
      "Mirror one winner now."]),
    ("Set a 7-day",
     ["streak. Miss once, never twice.",
      "run. Never miss twice.",
      "chain. One slip max."]),
    ("Give",
     ["30 focused minutes. Guard them.",
      "half an hour. No phone.",
      "30 quiet minutes. Lock the door."]),
    ("Track one number inside",
     ["every day. Numbers must climb.",
      "daily. Watch the score.",
      "each night. Never stalls."]),
]


def _synth_steps(topic: str, parsed, taken=(), start: int = 1,
                 count: int = 4) -> list:
    """Novel topical steps when pools are exhausted. Returns bare idea
    texts (callers add the 'Step N:' prefix). Rotates verbs until each
    candidate is unseen (same-topic retry in one session stays novel)."""
    import itertools as _it
    import re as _re2
    core = ((parsed or {}).get("core", "") or "small business").strip()
    # Leading negatives read broken in a sentence ("no money side") —
    # drop them for the spoken line (coverage keeps the exact words).
    core = _re2.sub(r"^(no|not|never|without|zero)\s+", "", core,
                    flags=_re2.IGNORECASE).strip() or core
    # Trailing schedule words collide with detail tails ("get paid daily"
    # + "every day" chants). Drop them from the spoken core; coverage
    # still sees the exact topic words elsewhere.
    core = _re2.sub(r"\s+(daily|weekly|nightly|everyday|every day)$", "",
                    core, flags=_re2.IGNORECASE).strip() or core
    core = _show_core({"core": core})
    aud = f" for {parsed['audience']}" if (parsed or {}).get("audience") else ""
    taken_set = set(taken or ())
    out = []
    import hashlib as _hl
    for k in _it.count():
        if len(out) >= count or k > len(_SYNTH_VERBS) * 4:
            break
        vi = (start - 1 + k) % len(_SYNTH_VERBS)
        verb, details = _SYNTH_VERBS[vi]
        di = int(_hl.md5((topic + verb).encode()).hexdigest(), 16)
        di = (di + k) % len(details)
        detail = details[di]
        extra = "" if k < len(_SYNTH_VERBS) else f" Round {k // len(_SYNTH_VERBS) + 1}."
        cand = f"{verb} {core}{aud} {detail}{extra}"
        if cand in taken_set or any(cand in str(t) for t in taken_set):
            continue
        taken_set.add(cand)
        out.append(cand)
    return out


# Narrative beats: what a storyteller may say about a subject this run cannot
# read about. _synth_steps writes errands ("Reclaim one hour for X tonight",
# "Write down 3 X wins nightly") because the pool it grew from is a procedure —
# measured 2026-12-16 on an octopus short whose four beats were homework, which
# is the "course upsell wearing a story" the owner keeps pointing at. These
# frames talk about the TELLING of the subject instead. That is true whatever
# the pages said, so it survives an empty research shelf without inventing a
# youth career, a magnetite receptor or a source nobody holds.
_NARR_BEATS = (
    "{core} has a version everyone repeats, and a quieter one.",
    "What people quote about {core} is rarely what decided it.",
    "Ask what the story of {core} leaves out before you believe it.",
    "{core} did not arrive in the shape it is told in.",
    "Two retellings of {core} disagree about the middle.",
    "One detail in {core} carries the weight, not the famous one.",
    "Where {core} began is not where memory puts it.",
    "The loud claim about {core} has a footnote.",
)

# Report beats, same rule for a launch headline: a number, a party and a cost,
# framed as what the reporting holds rather than as a fact this run verified.
_NEWS_BEATS = (
    "Read {core} as three parts: what changed, for whom, at what cost.",
    "The headline on {core} carries one number and skips the rest.",
    "{core} has a trailer version and a fine-print version.",
    "What {core} costs somebody is the line no announcement prints.",
    "The date inside {core} outweighs the adjective around it.",
    "Who {core} is for changed twice before launch.",
    "Every {core} spec sheet carries one asterisk.",
    "The price of {core} is a range, not the single number quoted.",
)


def _synth_beats(core: str, taken=(), start: int = 1, count: int = 4,
                 grammar: str = "story") -> list:
    """Narrative beats naming the topic's own words, bare idea texts (the
    caller adds the lead-in). Like _synth_steps, rotates until each candidate
    is unseen, so two runs of one topic do not read the same four lines. The
    subject keeps its own casing: a frame mid-sentence must not turn "Khabib"
    into "khabib". Never raises: no core, nothing to say returns []."""
    import itertools as _it
    import hashlib as _hl
    _frames = (_NEWS_BEATS if str(grammar or "") == "news" else _NARR_BEATS)
    _c = " ".join(str(core or "").split())
    if not _c:
        return []
    # A subject longer than five words is already a sentence inside a frame;
    # the remainder is coverage's job, not the spoken line's.
    _c = " ".join(_c.split()[:5])
    _cap = _c[0].upper() + _c[1:] if _c[:1].islower() else _c
    taken_set = set(taken or ())
    out = []
    # Rotation salted by the subject: without it every unresearched story
    # opened with the same four frames in the same order (measured 2026-12-16
    # across five seeds), which is the chant this file exists to kill.
    _salt = int(_hl.md5(_c.encode()).hexdigest(), 16)
    for k in _it.count():
        if len(out) >= count or k > len(_frames) * 2:
            break
        frame = _frames[(_salt + start - 1 + k) % len(_frames)]
        cand = re.sub(r"\s+", " ", frame.replace(
            "{core}", _cap if frame.startswith("{core}") else _c)).strip()
        if cand in taken_set or any(cand in str(t) for t in taken_set):
            continue
        taken_set.add(cand)
        out.append(cand)
    return out


# The best material the offline writer has is the page this run already read.
# Measured 2026-12-16: an octopus short recited pigeon navigation from the
# animals lane pool while the research shelf for that very topic held sentences
# about cephalopod blood. A pool row is written for every subject in a lane at
# once; an excerpt is written about this one, and it arrives with a URL. These
# are QUOTED SHAPES, not verified claims -- the same standing an AI draft has
# before semantic review, and the arithmetic tooth still polices any figure
# inside them.
_MD_LINK_RX = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_URL_RX = re.compile(r"(?:https?://|www\.)\S+", re.I)
_CITE_RX = re.compile(r"\[(?:\d+[a-z]?|note\s*\d+|citation needed)\]"
                      r"|\((?:pdf|html|archived|subscription|live)\b[^)]*\)"
                      r"|\b(?:retrieved|accessed)\s+\d[^\s,.;)]*", re.I)
# Page furniture: a scraped menu is not a sentence about the subject.
_NAV_RX = re.compile(r"\b(?:cookie|sign in|log in|subscribe to continue|"
                     r"jump to navigation|all rights reserved|advertis"
                     r"(?:ing|ements?)|terms of (?:use|service)|"
                     r"read more|show more|menu|breadcrumb)\b", re.I)
_SENT_SPLIT_RX = re.compile(r"(?<=[.!?])\s+")
# A line that opens on a pronoun, a determiner pointing somewhere else, a bare
# verb, or a month is a fragment torn out of a paragraph. Measured 2026-12-16:
# "Is a minority owner of the NBA 's Golden State Warriors", "Story is about how
# the destinies of mankind", "October 2006, he and Steve Chen sold", "'s why
# there is an appeals system". None of them can be spoken alone, and the writer
# has a safe fallback, so refusing costs a line rather than a video.
_FACT_LEAD_RX = re.compile(
    r"^(?:is|are|was|were|be|been|being|has|have|had|do|does|did|will|would|"
    r"can|could|should|may|might|must|it|its|he|him|his|she|her|hers|they|"
    r"them|their|this|that|these|those|there|here|both|many|most|other|others|"
    r"such|one|two|first|second|example|examples|according|because|while|"
    r"after|before|if|when|where|which|who|what|how|and|or|but|so|as|also|"
    r"uses|used|using|includes|including|consists|found|founded|launched|born|"
    r"created|made|built|written|owned|known|called|story|stories|"
    r"yes|no|well|okay|note|see|instead|additionally|furthermore|however|"
    r"moreover|currently|originally|today|during|despite|along|near|until|"
    r"since|between|about|set|use|add|start|consider|try|get|keep|check|"
    r"click|download|read|write|turn|pick|choose|open|close|build|apply|"
    r"visit|learn|teach|follow|discover|find|make|take|give|show|want|need|"
    r"january|february|march|april|june|july|august|september|october|"
    r"november|december)\b", re.I)
# A spoken sentence needs a predicate. This is not a POS tagger: it is the
# handful of verbs an encyclopedic line actually uses, plus one morphological
# net (any 4+-letter word ending in "ed") because a whitelist alone threw away
# true, speakable lines -- "Khabib Nurmagomedov retired undefeated with 29 wins"
# has no listed verb in it. The list is what rejects nav strings, page titles and
# "Learn about working at Amazon.", which carry no finite verb at all.
_FACT_VERB_RX = re.compile(
    r"\b(?:is|are|was|were|be|been|being|has|have|had|does|do|did|says?|said"
    r"|means?|makes?|made|takes?|took|gives?|gave|opens?|created|founded"
    r"|launched|sold|bought|built|reports?|reported|offers?|includes?|uses?"
    r"|developed|introduced|announced|released|generates?|allows?|called"
    r"|known|works?|runs?|costs?|came|went|began|started|ended|stopped"
    r"|remained|serves?|supports?|provides?|produces?|grew|rose|fell|reached"
    r"|counts?|stands?|sits|holds?|won|lost|left|became|written|used|set"
    r"|aims?|designed)\b|\b[a-z]{4,}ed\b",
    re.I)
# Page furniture the cleanup above cannot see: breadcrumbs, upsells, legal
# boilerplate, list markers, a title wearing a period.
_FACT_JUNK_RX = re.compile(
    r"[><|]|[:\u2014]|https?|\.com\b|\.org\b|\d\s*\)|\bblog\b|\blogin\b|"
    r"\bsign[ -](?:in|up)\b|\bsubscribe\b|\bcookies?\b|\bcart\b|"
    r"\bequal opportunity\b|\bdoes not discriminate\b|\bcannot ship\b|"
    r"\bat this time\b|\ball rights reserved\b|\ba to z\b|\bopens in\b|"
    r"\blearn about\b|\bshop now\b|\breviews?\b|\bfaq\b|\bare you\b|"
    r"\bwhat can i\b|\bdon't\b|\bcan't\b|\bwon't\b|"
    r"\bencouraged to apply\b|\bmilitary spouse|\bused to talk about\b|"
    r"\b(?:he|she|they) (?:say|says|said)\b|\bin this article\b|"
    r"\bfantastic\b|\bamazing\b|\bawesome\b|\bincredible\b|\bultimate\b|"
    r"\bgame[ -]changer\b|\bunique opportunity\b", re.I)
# A clause that OPENS on a third-person pronoun points outside the line the
# viewer is hearing: "In October 2006, he and Steve Chen sold YouTube" and
# "Ishak was ranked 10469, it was 9122 in 2014". A pronoun inside its own clause
# is fine, because its antecedent is in the sentence -- "tasks assigned to
# students by their teachers" stands alone. "Both" without its "and" is a
# coordination whose other half stayed on the page.
_FACT_HE_RX = re.compile(
    r"(?:^|[,.;:]\s)(?:he|him|his|she|her|hers|they|them|their|it|its)\b", re.I)
_FACT_BOTH_RX = re.compile(r"\b(?:both|latter|former)\b", re.I)
# First and second person belong to the site, not to the story: "We're David &
# Marsden Kline, the owners & editors of SkillScouter.com." and "Depending on the
# app, you accumulate money" are true sentences about nothing the video is for.
# The whole line is about the subject, so any address at all is a listicle voice,
# and a refused line costs the writer one beat, not one video.
_FACT_ME_RX = re.compile(
    r"^(?:i|my|mine|me|we|our|us)\b|\b(?:i|we|you|they)['’][a-z]+\b|"
    r"\byou\b|\byour\b|\bwe\b|\bour\b|\bmy\b|\bmine\b", re.I)
# A sentence that ends on a single-letter abbreviation was cut by the splitter,
# not written by the author: "For over 25 years, NASA has supported a continuous
# U.S." reads as finished while the source says "U.S. presence in space".
_ABBR_END_RX = re.compile(
    r"(?:\b[A-Za-z]\.|\b(?:inc|ltd|corp|co|jr|sr|st|no|vs|etc|ave|blvd|rd|mt|"
    r"ft|mr|mrs|ms|dr|prof|approx|dept)\.)\s*$", re.I)
# Dropping non-ASCII is what keeps the voice track clean, and it shreds a
# foreign name into "Fritz L ck". A whole word that is one letter, framed by
# spaces, is that hole showing its face -- and only when framed by spaces, so
# "Tiffany's" and "L'Allemand" stay. Measured 2026-12-16: the first version of
# this pattern read the "s" after any apostrophe as a stray letter and refused
# every possessive, killing the only good line in an Audrey Hepburn shelf.
_LETTER_TOKEN_RX = re.compile(
    r"(?:^|(?<=\s))(?!a\b|A\b|I\b)[A-Za-z](?=[\s.,;:!?])")
# Some pages advertise a subject instead of describing it. A dictionary's example
# sentence ("You can't compare the two cities") was retrieved for a software
# topic; a store listing ("offers lenders a unique opportunity") is the company
# talking itself up. Both are true strings and neither is narration.
_FACT_AD_HOSTS = ("play.google.com", "apps.apple.com", "facebook.com",
                  "instagram.com", "twitter.com", "x.com", "linkedin.com",
                  "tiktok.com")


def _host_blocked(site: str) -> bool:
    _s = str(site or "").lower().strip()
    if not _s:
        return False
    if "dictionary" in _s or "thesaurus" in _s:
        return True
    if _s.startswith("www."):
        _s = _s[4:]
    return _s in _FACT_AD_HOSTS


# Two shouting words in one line means a heading or a button, not prose.
_CAPS_RX = re.compile(r"\b[A-Z]{4,}\b")
_SLASH_RX = re.compile(r"[a-z]/[a-z]", re.I)


def _fact_line(raw: str, words=(), budget: int = 110, site: str = "",
               pick: int = 0) -> str:
    """One whole speakable sentence out of a retrieved excerpt, or "" when the
    excerpt cannot be said in one breath. Never raises."""
    try:
        if _host_blocked(site):
            # A dictionary entry's example sentence is not a fact about the
            # topic: "You can't compare the two cities" was retrieved for a
            # software topic and would have been read aloud as its content.
            return ""
        _t = _MD_LINK_RX.sub(r"\1", str(raw or ""))
        _t = _URL_RX.sub(" ", _t)
        _t = _CITE_RX.sub(" ", _t)
        _t = _t.replace("\u201c", '"').replace("\u201d", '"')
        _t = _t.replace("\u2018", "'").replace("\u2019", "'")
        _t = _t.replace("\u00a0", " ").replace("\u2026", " ")
        _t = re.sub(r"[^\x20-\x7e]", " ", _t)
        _t = re.sub(r"\s+", " ", _t)
        _t = re.sub(r"\s+([.,;:])", r"\1", _t)
        # Wikipedia-style tokenizing leaves "NBA 's" and "Karim ." behind; the
        # space belongs to nothing and reads as a stumble in the voice track.
        _t = re.sub(r"\s+'", "'", _t).strip()
        if not _t or '"' in _t or _NAV_RX.search(_t):
            return ""
        _want = {str(w).lower() for w in (words or ()) if len(str(w)) >= 4}
        # WHOLE SENTENCES ONLY. The earlier version chopped an over-long
        # sentence at a comma and capped it with a period, which manufactured a
        # claim the source never made: "Enterprise teams can use Canva when they
        # need a governed way for employees across departments to create." is
        # not a sentence. A passage whose every sentence is too long for one
        # breath contributes nothing, and the writer falls back safely.
        #
        # A sentence must also name the topic. Measured 2026-12-16: a side-
        # hustle topic retrieved a film article and the writer was ready to say
        # "The film's sets were designed by the art directors Hans Sohnle and
        # Fritz L ck." Taking any sentence that merely reads well is how
        # an irrelevant page becomes the video's content.
        _sents = [s.strip() for s in _SENT_SPLIT_RX.split(_t)
                  if s.strip().endswith(".") and 6 <= len(s.split()) <= 20
                  and len(s.strip()) <= budget
                  and not _ABBR_END_RX.search(s.strip())
                  and any(w in _want for w in re.findall(r"[a-z]{4,}",
                                                          s.lower()))]
        if pick >= len(_sents):
            return ""
        _pick = _sents[pick]
        _pick = re.sub(r"\s+([.,;:])", r"\1", _pick.strip(" ,;:-")).strip()
        if not _pick[:1].isalpha() or _FACT_LEAD_RX.match(_pick):
            return ""
        if _pick[:1].islower():
            _pick = _pick[:1].upper() + _pick[1:]
        _words = _pick.split()
        if len(_words) < 6 or len(_pick) > budget:
            return ""
        if _words[0][:1].isdigit() or _FACT_JUNK_RX.search(_pick):
            return ""
        if _LETTER_TOKEN_RX.search(_pick):
            return ""
        if _FACT_HE_RX.search(_pick):
            return ""
        if _FACT_BOTH_RX.search(_pick) and not re.search(
                r"\band\b", _pick, re.I):
            return ""
        if not _FACT_VERB_RX.search(_pick) or _FACT_ME_RX.search(_pick):
            return ""
        if len(_CAPS_RX.findall(_pick)) > 1 or _SLASH_RX.search(_pick):
            return ""
        return _pick
    except Exception:  # noqa: BLE001
        return ""


def _fact_steps(topic: str, taken=(), count: int = 4) -> list:
    """[(spoken line, source url)] from the pages this topic was written from.
    [] when nothing was read, so the caller keeps its pool. Never raises."""
    try:
        import research_engine as _rF
        _res = _rF.load_cached(topic or "") or {}
        _srcs = _rF.evidence_sources(_res)
    except Exception:  # noqa: BLE001
        return []
    try:
        _words = {w for w in re.findall(r"[a-z]{4,}", str(topic or "").lower())
                  if w not in TOPIC_FILLER}
    except Exception:  # noqa: BLE001
        _words = set()
    taken_set = set(str(t) for t in (taken or ()))
    rows = []
    for _s in _srcs:
        _url = str(_s.get("url", "") or "")
        try:
            # evidence_sources carries id/url/text only; the host is what says
            # whether this excerpt came from an encyclopedia or a store page.
            import urllib.parse as _upF
            _host = (_upF.urlsplit(_url).hostname or "").lower()
        except Exception:  # noqa: BLE001
            _host = ""
        rows.append((str(_s.get("text", "") or ""), _url, _host))
    out, seen = [], set()
    # Spread across the pages before taking a second sentence from any one of
    # them: three sentences from one article is a single source restated, while
    # one sentence each from three pages is the topic seen from three angles.
    for _nth in range(3):
        for _txt, _url, _host in rows:
            if len(out) >= count:
                break
            _line = _fact_line(_txt, _words, site=_host, pick=_nth)
            if not _line or _line.lower() in seen:
                continue
            if any(_line in t or t in _line for t in taken_set if t):
                continue
            seen.add(_line.lower())
            taken_set.add(_line)
            out.append((_line, _url))
    return out


# Chant-killers: one idea, one closer, one echo per video, and no
# content word chanting across 4+ lines (proven: "fluff" x5 in a shipped
# video). Topic words are exempt — naming the subject is the job.
_VARIETY_STOP = {"step", "this", "that", "these", "those", "with", "from",
                "your", "have", "will", "just", "into", "more", "what",
                "when", "they", "them", "then", "than", "here", "there",
                "while", "after", "before", "every", "never", "always",
                "their", "and", "for", "you", "the", "are", "was"}

_TAIL_HEADS = ("zero fluff", "copy it tonight", "start it tonight",
               "perfect for", "a real ", "that's ", "pure ",
               "small move", "do it ugly", "start tonight, thank",
               "copy it before bed", "bank it before bed",
               "log it before bed", "run this", "repeat daily for",
               "do it before bed", "start your", "done right",
               "starts with one trip", "do this", "tomorrow morning",
               "on monday", "lands friday", "thank yourself friday",
               "this weekend", "start now")


def _echo_tails(core: str, yr: str, niche: str = "", topic: str = "") -> list:
    """Six coverage echoes - ALL carry the subject core. Deliberately
    DISJOINT from step closers: shared phrases made 'unused' meaningless
    and the same echo won every pick (proven: 25/100 dup rate). Core
    singularized so tails read as English. Never raises.

    A story lane gets no core at all. Splicing a stripped topic into a
    command made lines like "Run this player released 7 days straight"
    (measured 2026-12-16 on a Sports draft): the core of a biography is not a
    thing a viewer can run, and the stripped words are not a noun phrase. A
    report gets the same treatment for the same reason - "Run this nvidia 7
    days straight" was stamped on the Tech shelf the same morning, assigning a
    habit to a viewer who is only being told what a product costs."""
    _grammar = script_grammar(topic or "", niche or "")
    if _grammar == "news":
        return [" That is the line to read twice.",
                " It is on the page, not in the demo.",
                " Compare it before you decide.",
                " That is the number to hold them to.",
                " Write it down next to the price.",
                " Nothing else in the post changes that."]
    if _grammar == "story":
        # No factual assertions: "Two witnesses wrote that down" would be the
        # channel swearing to a document nobody read. These close a beat and
        # point at the next one; they claim nothing about the world.
        return [" Remember that part.",
                " That sets up the turn.",
                " The next part is the expensive one.",
                " Hold that for a second.",
                " That is where it changes.",
                " Keep that number in mind."]
    words = []
    for w in _show_core({"core": core}).split():
        words.append(w)
    core = " ".join(words) or "it"
    # A frame and the subject can open with the same word: "Your first {core}
    # win" with the core "first $100" shipped "Your first first $100 win lands
    # Friday" (measured 2026-12-16). One word, once.
    _raw = [f" Run this {core}{yr} 7 days straight.",
            f" That's {core}{yr} done right.",
            f" Start your {core}{yr} Monday.",
            f" This {core}{yr} starts with one trip.",
            f" Your first {core}{yr} win lands Friday.",
            f" Do this {core}{yr} daily."]
    return [re.sub(r"(?i)\b(\w+)(?:\s+\1)\b", r"\1", _r) for _r in _raw]


def _pick_tail(existing_texts, tails: list, need_words=(),
               avoid=(), last=None) -> str:
    """Tail whose content words least repeat what's already said, preferring
    one not yet used. need_words (topic names): when the line names nothing,
    only tails carrying the subject qualify — an echo without the topic
    echoes nothing. avoid: tails already handed to other lines; an avoided
    shape is only reused once every fresh shape is gone, because coverage
    alone used to re-pick the same tail on two neighbouring lines (measured
    2026-12-16: 4 of 40 shuffles closed two lines in a row with "Do this side
    hustle daily."). Never raises."""
    try:
        import re as _re
        from collections import Counter as _C
        bag = _re.findall(r"[a-z]{4,}", " ".join(existing_texts).lower())
        freq = _C(w for w in bag if w not in _VARIETY_STOP)
        joined = " ".join(existing_texts)
        need = [w.lower() for w in (need_words or [])]
        _av = {str(a).strip().lower() for a in (avoid or ()) if a}
        _lst = str(last or "").strip().lower()
        best, best_key = tails[0], None
        for tl in tails:
            words = [w for w in _re.findall(r"[a-z]{4,}", tl.lower())
                     if w not in _VARIETY_STOP]
            # Whole words only. As a substring test the headline connective
            # "that" matched the frame word "That's", so exactly one of the six
            # echoes counted as naming the subject and the coverage gate (first
            # key) stamped it on all six nameless lines (measured 2026-12-16:
            # "5 side hustles that pay $1,250 a month" ended every line with
            # "That's side hustle done right.").
            _tw = set(_re.findall(r"[a-z]+", tl.lower()))
            covers = (not need) or any(
                n in _tw or (n.endswith("s") and n[:-1] in _tw)
                or any(w == n or (w.endswith("s") and w[:-1] == n)
                       for w in _tw) for n in need)
            key = (tl.strip().lower() == _lst,
                   tl.strip().lower() in _av,
                   not covers,
                   tl in joined,
                   sum(freq.get(w, 0) for w in words))
            if best_key is None or key < best_key:
                best, best_key = tl, key
        return best
    except Exception:  # noqa: BLE001
        return tails[0]


# Words that open a headline without naming anything: "how to start a candle
# business" is about the candle business, not about "how", "to" or "start".
_ECHO_SCAFFOLD = frozenset((
    "how what why when where to for a an the do does did can could will would"
    " i we you your my our their it its this that these those ways way tips"
    " much many more most cost costs price prices"
    " ideas trick tricks method methods guide tutorial step steps day daily"
    " best top easy quick simple cheap free fast weird from with without".split()))

# A bare verb cannot sit in a noun slot: "Run this start a candle business 7
# days straight" (measured 2026-12-16) reads as nonsense because the topic
# core kept the headline's own verb. Only the LEADING verb goes; the object
# phrase is the subject the frames need.
_ECHO_VERBS = frozenset((
    "start starts starting make makes making build builds building create"
    " creates create grow grows growing launch launches selling sell sells"
    " flip flips earning earn getting get open opens fixing fix repair"
    " writes write using use try tried packing pack buying buy renting rent"
    " turning turn running run pricing price shipping ship automating"
    " automate printing print coding code designing design cooking cook"
    " saving save investing invest trading trade marketing managing manage"
    " pack fixing costing asking keeping".split()))

# Prepositions and articles cannot end a spoken subject: "supplements for
# muscle recovery after 40" trimmed to "...recovery after" and shipped as
# "This supplements for muscle recovery after takes 20 minutes a day".
_ECHO_STRAND = frozenset((
    "for with to in on at by of from about into onto over under after before"
    " during while that which a an the your my our their his her and or but"
    " per via past than then so as".split()))


def _nominalize(words):
    """Turn a scraped topic core into the noun phrase the echo frames need.
    Scaffolding and a leading headline verb go; a stranded trailing function
    word goes. Refuses to strip below 2 words, and returns the input rather
    than an empty or single-letter husk. Never raises."""
    try:
        w = list(words or [])
        if not w:
            return w
        # Leading scaffolding, then a headline verb and any article it dragged
        # along, then any further determiner. Stop as soon as the first word is
        # a real subject word so "AI tools" and "$0.50 soap business" survive.
        while len(w) > 2 and w[0].lower() in _ECHO_SCAFFOLD:
            w = w[1:]
        if len(w) > 2 and w[0].lower().rstrip("s") in _ECHO_VERBS:
            w = w[1:]
            # The verb was holding up a whole clause: "pack for a 3-day hike"
            # is "for a 3-day hike" the moment "pack" goes, and a leading
            # preposition is just more scaffolding over the real subject.
            for _ in range(3):
                if len(w) <= 2:
                    break
                if w[0].lower() in _ECHO_SCAFFOLD or w[0].lower() in (
                        "a", "an", "the", "your", "my", "one", "this", "that"):
                    w = w[1:]
                else:
                    break
        while len(w) > 2 and w[-1].lower() in _ECHO_STRAND:
            w = w[:-1]
        # A determiner or a bare hyphen-modifier with no noun behind it is a
        # broken fragment: "pack for a 3-day" is not a subject.
        while (len(w) > 2 and re.search(r"[-/]", w[-1] or "")
               and w[-2].lower() in ("a", "an", "the", "one", "two")):
            w = w[:-2]
        # An audience tail belongs to the {who} slot, not to the subject:
        # "candle business for beginners at home" echoed as "Start your candle
        # business for beginner Monday" (measured 2026-12-16). The frame names
        # the viewer already, so the subject carries it twice.
        _aud = frozenset(("beginners", "beginner", "novices", "novice",
                          "kids", "children", "students", "seniors", "adults",
                          "nurses", "teachers", "writers", "creators",
                          "photographers", "freelancers", "begining"))
        while (len(w) > 2 and re.fullmatch(r"[a-z]+s?", w[-1].lower() or "")
               and w[-1].lower().rstrip("s") in {a.rstrip("s") for a in _aud}
               and w[-2].lower() in ("for", "of", "to", "with", "in", "at",
                                     "aimed", "made")):
            w = w[:-2]
        # A trailing prepositional phrase is scope, not subject: "candle
        # business for beginners at home" is a candle business, and every frame
        # that spliced the whole tail read as a broken sentence (measured
        # 2026-12-16). Money and numbers stay; "grinder under $80" is both the
        # subject and the hook.
        _prep = frozenset(("for", "with", "to", "in", "at", "on", "of", "from",
                           "by", "and", "or", "that", "which", "who", "aimed",
                           "made", "using", "like"))
        for _ in range(3):
            _i = max([k for k, x in enumerate(w)
                      if k > 0 and x.lower().strip(".,;:") in _prep] or [-1])
            if _i <= 0 or len(w) - _i < 1 or len(w[:_i]) < 2:
                break
            if re.search(r"[$\d]", " ".join(w[_i:])):
                break
            w = w[:_i]
        if len(w) >= 2:
            return w
        if len(w) == 1 and (w[0] or "").lower() in (
                _ECHO_SCAFFOLD | _ECHO_VERBS | _ECHO_STRAND):
            return list(words or [])
        # One word survives: take it only when it is an actual thing. Stripping
        # "pack for a 3-day" down to "3-day" is a worse subject than the
        # original phrase, and a digit/hyphen husk cannot fill a noun slot.
        if len(w) == 1 and re.search(r"[a-z]", w[0] or ""):
            return w
        return list(words or [])
    except Exception:  # noqa: BLE001
        return list(words or [])


# A count is not a plural to shave. Measured 2026-12-16: the Travel lane sang
# "Your first Lisbon in three day client" and "That's Lisbon in three day done
# right" because the display singularizer cut "days" out of the topic.
_COUNT_WORD_RX = re.compile(
    r"(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
    r"twelve|twenty|thirty|forty|fifty|hundred|thousand|dozen|couple|few|"
    r"several|many|some)", re.I)


def _show_core(parsed) -> str:
    """Display form of a topic core: singularized words so rendered lines
    read as English ('side hustle beginner', never 'side hustles
    beginners plays'). Rendering only — coverage/twin logic keeps exact
    words. Never raises."""
    try:
        words = ((parsed or {}).get("core", "") or "small business").split()
        # Never-plural s-words: the naive s-strip turned "this" into
        # "thi" on a shipped video. Pronouns, verbs and Latin endings
        # are not plurals — hands off.
        _never_plural = {
            "this", "that", "these", "those", "thus", "his", "has",
            "does", "goes", "was", "is", "alias", "bias", "bonus",
            "canvas", "census", "chaos", "cosmos", "focus", "fungus",
            "lens", "news", "status", "virus",
        }
        # A frame already owns the determiner: "This {core} takes 20 minutes a
        # day" filled with the headline's own "this soap business" shipped as
        # "This this soap business takes 20 minutes a day" (measured 2026-12-16
        # on the Finance shelf). The subject is the noun phrase, not its
        # pointer, so the pointer goes here and every pool is fixed at once.
        words = _topic_tail_trim(list(words))
        # The subject, not the headline's scaffolding: "how to start a candle
        # business" is a candle business, and "supplements for muscle recovery
        # after" has no subject at all once the stranded preposition goes.
        words = _nominalize(words)
        while (len(words) > 1
               and words[0].lower() in ("this", "that", "these", "those",
                                        "a", "an", "the")):
            words = words[1:]
        # A leading count is the headline's number, not the subject: "5 side
        # hustles that pay $1,250 a month" gave "5 side hustle", and the frames
        # then read "This 5 side hustle takes 20 minutes a day". The money
        # figures stay ("$0.50 soap business" is the subject and the hook).
        while len(words) > 1 and re.fullmatch(r"\d{1,3}", words[0]):
            words = words[1:]
        out = []
        _prev = ""
        for w in words:
            # Pronouns read broken in tails ("side hustle YOU") — drop them,
            # but never leave fewer than 2 words (coverage still needs
            # namable subject words on screen).
            if (w.lower() in ("you", "your", "yours", "we", "they", "it")
                    and len([x for x in words if x.lower() not in
                             ("you", "your", "yours", "we", "they", "it")]) >= 2):
                continue
            _low = w.lower()
            # "NVIDIA unveils" is a brand and its verb, not a plural: the
            # s-strip made "Nvidia unveil" the spoken subject of a live Tech
            # short. Measured 2026-12-16 on the same run that shipped
            # "Nvidia unveil its: the $0 start I would use".
            if (len(w) > 3 and w.endswith("s")
                    and not w.endswith(("ss", "us", "is"))
                    and _low not in _never_plural
                    and _low not in _TOPIC_VERBS
                    and not _COUNT_WORD_RX.fullmatch(_prev.lower() or "")):
                w = w[:-1]
            out.append(w)
            _prev = w
        return " ".join(out) or "small business"
    except Exception:  # noqa: BLE001
        return "small business"


def _detect_tail(text: str, tails=()):
    """(found, base): does text end in a known tail? Closed tails must
    end the line (one trailing time-word allowed); open tails ('a real
    ...') need a tail-ender ending. Never raises."""
    try:
        import re as _re2
        t = (text or "").rstrip()
        low = t.lower()
        # The caller's own tail strings match exactly, first. Scanning heads
        # alone found "lands friday" INSIDE its own tail, cut the sentence in
        # half and re-appended the whole tail: "Your first X win. Your first
        # X win lands Friday." -- 107 doubled, unspeakable lines per .
        _cut = len(t)
        for tl in (tails or ()):
            _s = str(tl or "").strip()
            if _s and low.endswith(_s.lower()) and len(_s) < _cut:
                _cut = len(t) - len(_s)
        if _cut < len(t):
            base = t[:_cut].rstrip()
            if base and not base.endswith((".", "!", "?", ":")):
                base += "."
            return True, base
        _OPEN = {"a real ": ("play.", "plays.", "pays.", "works.", "play",
                             "plays", "pays", "works"),
                 "that's ": ("play.", "plays.", "pays.", "works.", "play",
                             "plays", "pays", "works"),
                 "pure ": ("play.", "plays.", "pays.", "works.", "play",
                           "plays", "pays", "works"),
                 "perfect for": ()}
        for head in sorted(_TAIL_HEADS, key=len, reverse=True):
            idx = low.rfind(head)
            if idx == -1:
                continue
            # tail must END the line: allow one trailing period and/or
            # one trailing time-word ("tonight"/"today"), which belong to
            # the tail being replaced, not the sentence.
            rest = low[idx + len(head):].strip().rstrip(".").strip()
            rest = _re2.sub(r"\s+(tonight|today)$", "", rest).strip()
            if head in _OPEN:
                enders = _OPEN[head]
                words = rest.split()
                if not enders:
                    ok = 0 < len(words) <= 2
                else:
                    ok = (0 < len(words) <= 5
                          and rest.endswith(enders))
            else:
                ok = rest in ("", "tonight", "today")
            if not ok:
                continue
            base = t[:idx].rstrip()
            if base and not base.endswith((".", "!", "?", ":")):
                base += "."
            return True, base
        return False, t
    except Exception:  # noqa: BLE001
        return False, text


def _swap_echo(text: str, new_tail: str, tails=()) -> str:
    """Replace a trailing known tail with the new one; append only when
    no known tail is present. Never raises."""
    try:
        _found, _base = _detect_tail(text, tails)
        if _found:
            return _base + new_tail
        return (text or "").rstrip() + new_tail
    except Exception:  # noqa: BLE001
        return text


def _cut_tail(entry) -> bool:
    """Remove a recorded tail (_tail provenance). Falls back to False
    (caller then uses _swap_echo detection). Exact, never guesses.
    Never raises."""
    try:
        t = (entry.get("text", "") or "").rstrip()
        rec = (entry.get("_tail") or "").strip().rstrip(".")
        if rec and t.lower().rstrip(".").rstrip().endswith(rec.lower()):
            t = t.rstrip()
            if t.endswith("."):
                t = t[:-1]
            t = t[:len(t) - len(rec)].rstrip()
            if t and not t.endswith((".", "!", "?", ":")):
                t += "."
            entry["text"] = t
            entry["_tail"] = ""
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def _set_echo(entry, new_tail: str, append_ok: bool = True,
              tails=()) -> bool:
    """One tail per line: cut the recorded one, else detect-and-swap.
    Returns True when an existing tail was replaced. Fresh appends happen
    only when append_ok (coverage echoes need them); variety passes use
    append_ok=False so tail-less lines (AI drafts, clean templates) are
    never touched. Records the new provenance. Never raises."""
    try:
        _before = entry.get("text", "") or ""
        _cut = _cut_tail(entry)
        _found, _base = _detect_tail(entry.get("text", ""), tails)
        _cand = (_base if _found else
                 (entry.get("text", "") or "").rstrip()) + new_tail
        # One ceiling, enforced here, so no caller can bolt a tail onto a
        # line the voice cannot say in one breath (the variety pass cut and
        # re-appended freely and shipped 116-char steps). Refusing after a
        # cut still leaves a shorter, speakable line.
        if len(_cand) > SPEAKABLE_MAX and len(_cand) >= len(_before):
            return False
        if _cut or _found:
            entry["text"] = _cand
            entry["_tail"] = new_tail
            return True
        if append_ok:
            entry["text"] = _cand
            entry["_tail"] = new_tail
        return False
    except Exception:  # noqa: BLE001
        return False


_NEED_STOP = frozenset((
    "that this these those what when where which who whom whose why how"
    " does do did doing will would can could should from into onto over under"
    " your yours their their our its more most less about here there then than"
    " very just have has had got get gets getting make makes made thing things"
    " best worst new real true want wants need needs start starts"
).split())


def _need_words(topic: str) -> list:
    """Topic name words for coverage-mandatory picks. A headline's grammar
    words ("that", "does", "its") are stripped: they name no subject, and a
    tail is not "about" them. Never raises."""
    try:
        import re as _rn
        return [w for w in _rn.findall(r"[a-z]{3,}", (topic or "").lower())
                if w not in TOPIC_FILLER and w not in _NEED_STOP]
    except Exception:  # noqa: BLE001
        return []


# Hard ceiling on one spoken line. studio_agents' Voice stage flags any line
# over this as unspeakable and marks the whole run FAILED, so every place
# that adds words to a line has to leave room for it -- measured against the
# finished line, never the line before the addition.
SPEAKABLE_MAX = 110


def _enforce_variety(script, topic: str, niche: str = "finance"):
    """Final chant-killer over a finished 8-line script: any NON-topic
    content word (5+ letters) appearing in 4+ lines gets its echo-tail
    occurrences swapped for fresh tails. Lines without a known tail are
    never touched (no mangling real writing). Never raises."""
    try:
        import re as _re
        # Every template line passes through here, so this is the one place
        # that can guarantee no double space reaches the captions or the
        # voice. Slots that expand to "" ("{geo_tail}" with no country) left
        # "Women  run these exact plays" -- the TTS paused mid-sentence and
        # the .ass subtitle writer kept the gap.
        for _e in script:
            if isinstance(_e, dict) and isinstance(_e.get("text"), str):
                # One seam per spoken line, on the way out: a frame and a pool
                # row written by different hands can each bring a colon, and
                # "Ps2 Startup Sound: Two years in four lines: the rise..." is
                # what that collision sounds like in the captions.
                _e["text"] = _re.sub(r"\s+", " ",
                                     _one_seam(_e["text"])).strip()
        names = {w for w in _re.findall(r"[a-z]{3,}", (topic or "").lower())
                 if w not in TOPIC_FILLER}
        texts = [(l.get("text", "") if isinstance(l, dict) else str(l))
                 for l in script]
        bag = _re.findall(r"[a-z]{5,}", " ".join(texts).lower())
        from collections import Counter as _C
        freq = _C(w for w in bag
                  if w not in _VARIETY_STOP and w not in names)
        over = {w for w, c in freq.items() if c >= 4}
        if not over:
            return script
        p = parse_topic(topic or "")
        tails = _echo_tails(_show or p.get("core", ""),
                            f" {p['year']}" if p.get("year") else "",
                            getattr(self, "niche", ""), topic or "")
        _used = []
        for e in script:
            if not isinstance(e, dict):
                continue
            t = e.get("text", "")
            low = t.lower()
            if not any(w in low for w in over):
                continue
            others = [x.get("text", "") if isinstance(x, dict) else str(x)
                      for x in script if x is not e]
            # A tail already handed to another line this pass counts as
            # already said. With one core in all six shapes the content-word
            # score ties everywhere (measured 2026-12-16: seven lines, all
            # ending "That's side hustle done right."), and the repeat flag was
            # the only thing that could break the tie.
            new_tail = _pick_tail(others + _used, tails,
                                  _need_words(topic), avoid=_used,
                                  last=(_used[-1] if _used else None))
            _used.append(new_tail)
            _set_echo(e, new_tail, append_ok=False, tails=tails)
            try:
                e["keywords"] = extract_keywords(e["text"], niche)
            except Exception:  # noqa: BLE001
                pass
        return script
    except Exception:  # noqa: BLE001
        return script


# Question words that open a scouted title are never the subject: "What is
# the most profitable business" is ABOUT "profitable business", and leaving
# the interrogative inside the spliced subject puts "the what profitable
# business play" on screen and in the voiceover.
_QUESTION_SCAFFOLD = {
    "what", "why", "which", "who", "whom", "whose", "when", "where",
    "how", "is", "are", "was", "were", "be", "been", "being", "am",
    "does", "do", "did", "can", "could", "should", "would", "will",
    "shall", "may", "might",
}

_NON_PEOPLE = {
    "cash", "money", "profit", "profits", "income", "revenue", "fun",
    "time", "free", "luck", "sale", "sales", "resale", "tax", "growth",
    "scale", "success", "notes", "quotes", "real", "money.", "work",
    "weekends", "a", "an", "the", "less", "more", "best", "top", "quick",
    "easy", "extra", "side", "passive", "business", "businesses",
}
_ROLE_EXACT = {
    "her", "him", "you", "them", "us", "me", "everyone", "anyone",
    "beginners", "beginner", "moms", "dads", "teens", "students", "women",
    "men", "people", "adults", "kids", "children", "freelancers",
    "creators", "owners", "players", "buyers", "sellers", "workers",
    "travelers", "gamers", "coders", "writers", "runners", "lifters",
    "nurses", "teachers", "drivers", "athletes", "wives", "husbands",
    "friends", "family", "renters", "homeowners", "caregivers",
}
_ROLE_SUBSTR = (
    "student", "teen", "parent", "mom", "dad", "guy", "girl", "wom",
    "man", "people", "person", "worker", "freelanc", "employ", "boss",
    "owner", "creator", "player", "buyer", "seller", "kid", "child",
    "adult", "beginner", "newbie", "novice", "household", "wife",
    "husband", "sister", "brother", "friend", "runner", "lifter",
    "traveler", "gamer", "coder", "writer", "designer", "driver",
    "nurse", "teacher", "athlete", "renter", "maker", "trader",
    "coach", "founder", "hustler", "prepper", "commuter", "viewer",
)


def _audience_names_people(cand: str) -> bool:
    """Does 'for X' at the end of a topic actually name a group of people?

    parse_topic's regex has no way to tell "flipping for women" from
    "flipping for cash", and audience feeds two grammar slots that only
    accept people: {who} ("gifts for cash") and {folks}, the subject of the
    proof line. With "cash" in that slot the channel shipped "Cash doing
    this clear real money every month." as the proof of a rendered video --
    word salad, and the least human line in it.
    """
    low = (cand or "").strip().lower()
    if not low:
        return False
    _words = low.split()
    if _words[-1] in _NON_PEOPLE or low in _NON_PEOPLE:
        return False
    if low in _ROLE_EXACT:
        return True
    return any(_h in _w for _w in _words for _h in _ROLE_SUBSTR)


def parse_topic(topic: str) -> Dict:
    """Split 'best small business ideas 2026 for women' into usable parts."""
    import re as _re
    t = (topic or "").strip()
    # Curly apostrophes split tokens ("Doesn’t" -> "Doesn"+"t"): normalize
    # then drop negation fragments so the core never becomes "... doesn".
    t = t.replace("\u2019", "'").replace("\u2018", "'").replace("’", "'")
    t = _re.sub(r"n['’]t\b", "", t, flags=_re.IGNORECASE)
    t = _re.sub(r"\s+", " ", t).strip()
    year = (_re.search(r"\b(20\d{2})\b", t) or [None, None])[1]
    geo = ""
    m = _re.search(r"\bin\s+([A-Za-z ]+?)(?:\s+20\d{2})?$", t, flags=_re.IGNORECASE)
    if m and len(m.group(1).split()) <= 2:
        geo = m.group(1).strip()
    aud = ""
    m = _re.search(r"\bfor\s+([A-Za-z &,'-]+?)(?:\s+in\s+[A-Za-z &,'-]+?)?(?:\s+20\d{2})?$", t, flags=_re.IGNORECASE)
    if m and len(m.group(1).split()) <= 4:
        _cand = m.group(1).strip().replace("&", "and").strip()
        _cand = _re.sub(r"\s+", " ", _cand)
        aud = _cand if _audience_names_people(_cand) else ""
    if not aud:
        # "as a teenager / as an adult" pattern (proven: teenager topics
        # parsed audience="" so B-roll went office-only globally).
        m2 = _re.search(r"\bas\s+(?:a|an)\s+([A-Za-z ]+?)(?:\s+20\d{2})?$", t, flags=_re.IGNORECASE)
        if m2 and len(m2.group(1).split()) <= 3:
            aud = m2.group(1).strip()
    skip = set(TOPIC_FILLER) | set(aud.lower().replace("and", " ").split()) | set(geo.lower().split())
    # Contraction fragments must never become the subject ("doesn", "t").
    skip |= {"doesn", "don", "isn", "aren", "wasn", "weren", "hasn",
             "haven", "hadn", "won", "wouldn", "couldn", "shouldn",
             "does", "do", "did", "t", "s", "re", "ve", "ll", "d", "m"}
    # Question scaffolding is not the subject either. A scouted title is
    # often a question, and "core" is spliced into every template line as
    # the noun phrase -- so leaving "what" in produced the shipped line
    # "The $200 what profitable business play: 20 minutes a day". Broken
    # English in the second breath is the single most obvious "this was
    # generated" tell a viewer gets. Guarded: if stripping would empty the
    # subject, the question words stay.
    _keep = [w for w in _re.findall(r"[A-Za-z][\w-]*", t.lower())
             if w not in skip | _QUESTION_SCAFFOLD]
    if _keep:
        skip |= _QUESTION_SCAFFOLD
    words = [w for w in _re.findall(r"[A-Za-z][\w-]*", t.lower()) if w not in skip]
    core = " ".join(words[:3]) or "small business"
    return {"raw": t, "core": core, "audience": aud, "geo": geo, "year": year or ""}


def audience_ideas(parsed: Dict):
    bag = set((parsed["audience"] + " " + parsed["core"] + " " + parsed["geo"]).lower().split())
    for keys, ideas in AUDIENCE_IDEAS:
        if bag & keys:
            return ideas
    return DEFAULT_IDEAS

def extract_keywords(text: str, niche: str) -> List[str]:
    words = re.findall(r'\b\w+\b', (text or "").lower())
    niche_kws = NICHE_KEYWORDS.get((niche or "finance").lower(), NICHE_KEYWORDS["finance"])
    found = [w for w in words if w in niche_kws and len(w) > 3]
    return list(set(found))[:3]


_SHOT_STOP = frozenset("""a an the your my our their his her its and or of to
in on at with is are be this that these those you i we they it as by how what
why for from will can just more most very then than so if but not no do does
did has have had was were am per each one two three""".split())

# Words that name no picture. Measured 2026-11-11: 84 of 576 spoken lines in
# the archive were searched with ONE word, and these are what they were --
# "under", "numbering", "specifics", "concrete", "follow", "profit". A stock
# engine answers them with anything, so the line wears a stranger's footage.
_SHOT_NON_VISUAL = frozenset("""follow save subscribe comment share like click
link bio dm under numbering specifics concrete help profit client payday
wins win today tonight tomorrow yesterday step steps thing things way ways
""".split())


def shot_query(keyword: str = "", line_text: str = "", core: str = "",
               anchor: str = "", visual_query: str = "", avoid=()) -> str:
    """A stock search that names a subject AND something about it, or "".

    One word is not a shot list: "brush" returns a hairbrush over a line about
    cleaning trash bins, and no amount of ranking afterwards can fix a pool
    that was never asked for the bins. The subject leads (the shot phrase,
    then the keyword, then the topic's core), the line's own words fill the
    rest, and the niche anchor is the last resort. Two to four content words,
    order kept, never raising. "" means it could not be made into a shot --
    the caller must quarantine it, not search it."""
    try:
        _avoid = {str(w).lower() for w in (avoid or ())}
        seen, out = set(), []

        def take(src, skip_non_visual=False):
            for w in re.findall(r"[a-z0-9][a-z0-9'\-]*", str(src or "").lower()):
                w = w.strip("'-")
                if (not w or w in seen or w in _SHOT_STOP or w in _avoid
                        or len(w) < 3):
                    continue
                if skip_non_visual and w in _SHOT_NON_VISUAL:
                    continue
                seen.add(w)
                out.append(w)
                if len(out) >= 4:
                    return

        take(visual_query)
        take(keyword, skip_non_visual=True)
        take(core)
        take(line_text, skip_non_visual=True)
        take(anchor)
        return " ".join(out[:4]) if len(out) >= 2 else ""
    except Exception:  # noqa: BLE001
        return ""

def _film_of_topic(topic: str) -> str:
    """Film title from a movie topic: strip fact/show scaffolding, keep the
    name. 'best behind the scenes harry potter' -> 'Harry Potter'.
    Movies niche only — every line of the script is then pinned to it."""
    import re as _re
    drop = set(TOPIC_FILLER) | {"did", "know", "fact", "facts", "behind",
                                "scene", "scenes", "movie", "movies", "film",
                                "films", "story", "stories", "best", "top",
                                "new", "shocking", "secret", "secrets",
                                "unknown", "things", "about", "you", "your",
                                "yours", "this", "that", "these", "those",
                                "what", "which", "who", "whom", "whose"};
    words = [w for w in _re.findall(r"[A-Za-z][\w-]*", (topic or "").lower())
             if w not in drop]
    return " ".join(w.capitalize() for w in words[:3])


def _tale_of_topic(topic: str) -> str:
    """Tale name from a stories topic: strip genre scaffolding, keep the
    subject. 'scary stories empty house' -> 'Empty House'. Stories niche
    only — every template line pins to it via {tale} (like {film})."""
    import re as _re
    drop = set(TOPIC_FILLER) | {"scary", "stories", "story", "myths",
                                "myth", "legend", "legends", "horror",
                                "mystery", "mysteries", "unsolved",
                                "ancient", "ghost", "ghosts", "haunted",
                                "creepy", "tale", "tales", "dark"}
    words = [w for w in _re.findall(r"[A-Za-z][\w-]*", (topic or "").lower())
             if w not in drop]
    return " ".join(w.capitalize() for w in words[:3])


# Coverage synonyms: an AI draft saying "income" is ABOUT "money"
# (proven: Groq's first draft aborted at 0/8 while being perfectly topical).
# Literal matching stays the base; synonyms only rescue, never inflate —
# the Harry Potter about-nothing case still scores 0.
_COVER_SYNONYMS = {
    "money": ("money", "income", "revenue", "cash", "profit", "pay",
              "earn", "salary", "$"),
    "online": ("online", "internet", "remote", "digital", "from home",
               "laptop"),
    "hustle": ("hustle", "freelance", "gig", "clients", "agency", "income",
               "revenue", "side hustle"),
    "side": ("side", "freelance", "extra", "part-time"),
    "make": ("make", "earn", "build", "create", "generate"),
    "business": ("business", "company", "startup", "brand", "store",
                 "agency"),
    "workout": ("workout", "training", "exercise", "gym", "fitness"),
    "food": ("food", "meal", "cook", "recipe", "kitchen", "dinner"),
    "movie": ("movie", "film", "cinema", "hollywood"),
}

#: Naming a part names the whole — but only a part that belongs to it.
#:
#: Measured 2026-12-17 02:19, the first source-watched draft the repaired reader
#: ever returned: topic "Car Tricks and Clever Ideas for Easier Maintenance and
#: Repairs", eight lines that said "cabin air filter", "glove box", "engine air
#: filter", "the dash", "miles", "$30 mechanic fee" — a script any viewer reads
#: as being about cars, parked 0/8 because it never spelled the word "car". The
#: gate was not too strict, it was blind: it could match a word and a synonym of
#: a word, and had no way to know that a glove box is a car.
#:
#: The rule that keeps this from becoming a free pass, and the reason this is a
#: separate table from the synonyms above: **every entry must be something that
#: only that subject has.** "engine", "glove box", "sunroof", "spark plug" are
#: car things; "filter" and "oil" are not (a furnace has both, a kitchen has one)
#: so they stay out, exactly like the footage lane, which refuses a frying pan
#: under an oil-change line because a shared word is not the same picture. Each
#: entry is also >= 4 letters because coverage matches are substring matches —
#: "ac" would name a car from "exact", and "dash" is only allowed here on the
#: strength of the whole phrase "the dash".
_PART_OF = {
    "car": ("engine", "glove box", "sunroof", "spark plug", "oil change",
            "coolant", "alternator", "radiator", "cabin air filter",
            "tailpipe", "exhaust", "bonnet", "hood", "tyre", "tire",
            "brake pad", "wiper", "detailing", "mileage", "miles", "the dash",
            "mechanic", "garage", "kerb", "trunk", "bumper", "gearbox",
            "transmission", "number plate", "license plate", "windscreen",
            "headlight", "car wash"),
    "vehicle": ("engine", "boot", "trunk", "mileage", "number plate",
                "license plate", "windscreen", "bodywork", "road tax"),
    "truck": ("engine", "load", "freight", "trailer", "mileage",
              "diesel", "logbook", "haulage", "cargo"),
    "maintenance": ("service", "upkeep", "inspect", "tune-up", "wear",
                    "lubricate", "replace the filter"),
    "repair": ("mend", "patch", "weld", "replace", "respray",
               "recondition", "bodywork"),
    "house": ("kitchen", "attic", "basement", "roof", "gutter", "plumbing",
              "boiler", "wall", "ceiling", "room"),
    "home": ("kitchen", "attic", "basement", "gutter", "boiler", "plumbing",
             "closet", "ceiling"),
    "apartment": ("lease", "landlord", "kitchen", "bedroom", "building",
                  "deposit"),
    "phone": ("charging", "battery", "screen", "case", "storage", "apps",
              "sim card", "headphones"),
    "laptop": ("battery", "keyboard", "trackpad", "storage", "screen"),
    "computer": ("keyboard", "storage", "browser", "screen", "mouse"),
    "camera": ("lens", "sensor", "shutter", "tripod", "aperture", "zoom"),
    "travel": ("airport", "flight", "boarding", "passport", "luggage",
               "hotel", "itinerary", "layover", "customs", "gate"),
    "trip": ("airport", "flight", "hotel", "itinerary", "luggage", "baggage",
             "destination", "train"),
    "kitchen": ("fridge", "oven", "stove", "sink", "pantry", "cabinet",
                "dishwasher", "knife"),
    "bedroom": ("mattress", "wardrobe", "pillow", "sheet", "closet"),
    "skincare": ("serum", "moisturiser", "moisturizer", "cleanser",
                 "pores", "exfoliate", "sunscreen"),
    "workout": ("reps", "sets", "barbell", "dumbbell", "squat", "deadlift",
                "cardio", "form"),
    "dog": ("puppy", "leash", "bark", "walkies", "kennel", "fetch", "breed"),
    "cat": ("kitten", "litter", "purr", "scratching", "claws", "indoor"),
    "sleep": ("insomnia", "bedtime", "melatonin", "snoring", "pillow",
              "dreaming"),
    "dream": ("sleep", "nightmare", "lucid", "subconscious", "dreaming"),
    "coffee": ("espresso", "beans", "grinder", "brewing", "latte", "roast",
               "cups"),
    "history": ("century", "ancient", "empire", "dynasty", "battle", "king",
                "queen", "ruins", "artefact", "artifact", "civilisation",
                "civilization", "archaeologist", "decade"),
    "interview": ("host", "answers", "podcast", "clip", "guest", "camera"),
    "wedding": ("bride", "groom", "vows", "ceremony", "reception", "guests",
                "tiara", "aisle"),
    "money": ("banknote", "coins", "wallet", "interest", "debt"),
    "salary": ("gross", "raise", "bonus", "payslip", "take-home",
             "deductions"),
    "plane": ("wing", "cockpit", "runway", "altitude", "turbulence",
              "boarding"),
    "train": ("platform", "carriage", "track", "station", "signal", "fare"),
}
#: Aliases the plural-blind lookup in `_syns` cannot reach (different stems,
#: not different numbers).
_PART_OF["auto"] = _PART_OF["car"]
_PART_OF["automobile"] = _PART_OF["car"]


_INFL_STRIP = ("ings", "ies", "ing", "ers", "er", "ed", "es", "s", "y")
# A long root may sit behind one of these and still name the same subject:
# "reassembly" and "disassemble" are both about "assembling".
_DERIV_PREFIX = "(?:re|dis|un|over|mis|non)?"


def family_roots(w: str) -> list:
    """Roots of one topic word: "assembling" -> ["assembl"], "testing" ->
    ["test"], "prospecting" -> ["prospect"].

    Measured 2026-11-06 on the ten-click proof: click 9 ("Assembling
    flat-pack furniture for other people") parked on off_subject at 1/8
    while its lines said "spend one Saturday assembling", "faster
    reassembly" and "assemble a bookcase" -- the subject named every time,
    in the way a person actually says it. The literal test only looked for
    the topic's OWN letters, so a real script scored as about nothing, and
    the shipped corpus proves the law is the broken part: "Thrift Store
    Furniture Flipping For Cash", approved and published, scores 1/8.

    Roots are the safe half of a stem match: they only ever ADD words to a
    line that already carries the family, and an about-nothing Harry Potter
    draft still scores 0 because no inflection of the film's name appears.
    """
    out = []
    try:
        for strip in _INFL_STRIP:
            if not w.endswith(strip):
                continue
            root = w[:-len(strip)]
            if root[-1:] == root[-2:-1] and root[-1] not in "aeiou":
                root = root[:-1]          # runn -> run, plann -> plan
            if len(root) < 4:
                # "harry" folds to "harr" then "har", and a 3-letter root
                # reaches "hard", "harm" and "harvest". Refuse it.
                continue
            if root not in out:
                out.append(root)
    except Exception:  # noqa: BLE001
        return []
    return out


# B36 (measured 2026-11-06, output/*_spotcheck/lines.txt): 4 of the 14
# clicked scripts shipped the brain's OWN DELIBERATION as spoken lines --
# "Hmm, the user is asking for 4 short concrete beginner steps for
# organizing garages specifically for finance pu", "Maybe it's a typo?",
# "*Checks my knowledge", "I recall that in finance, flipping involves
# margins". They reach the script through a plain-text ask that has no shape
# (script_ai._ollama_ideas), so any 4-word string counts as a step. think=off
# does not stop this: that switch hides the reasoning CHANNEL, and the model
# simply wrote its thinking into the ANSWER instead.
#
# These markers are the model talking ABOUT the task rather than DOING it.
# Narrow on purpose: the house voice says "Want my call script? Comment
# CLOSE and I'll DM it to you" and "I'll walk you through it in 60 seconds"
# out loud, so a bare "I'll", "let me" or "make sense" would park real
# videos. Measured the day this was wired: 12 of the 552 lines that had
# already been spoken were deliberation, and 0 of the 594 strings this file
# can speak were flagged. test_reasoning_leak.py keeps both halves honest.
_LEAK_MARKERS = (
    "the user", "you want me to", "want me to list", "hmm",
    "let me unpack", "let me think", "let me consider", "let me start",
    "let me make sure", "i need to think", "i need to focus",
    "i need to consid", "i have to think", "i think", "i believe",
    "i recall", "i doubt", "i suggest", "i'll suggest", "i'll start",
    "i'll cover", "i'll go over", "i'll break down", "i'll note",
    "i'll make sure", "maybe it's a typo", "doesn't make sense",
    "don't make sense", "not make sense", "seems odd", "another thought",
    "first, i", "okay, the", "wait, this", "checks my", "as an ai",
    "in this context", "in finance context", "for finance purposes",
    "specifically for finance",
)


#: The words a script reaches for when it starts reporting on its OWN SOURCE
#: instead of the subject, and the shape that makes the sentence a measurement:
#: a demonstrative, a medium noun, a being/having/measuring verb, a number and
#: the unit it counts. Measured 2026-12-17 on the water-bottle shift, line 1 of
#: the aired script: "This YouTube short runs 552.1 seconds covering startup
#: plans." Nothing downstream objected -- coverage liked that it named the
#: subject, the entity alarm found nothing false in it, the evidence seal had a
#: page for the number -- and the viewer was told the length of a film he is
#: watching instead of anything about water bottles.
#:
#: The number and the unit are not decoration. An earlier draft of this law took
#: the medium word plus a verb alone and lit up on lines the channel says on
#: purpose: "The video editor charges 40 dollars an hour", "This clip shows the
#: exact weld a factory would charge for", "The footage from the drone is owned
#: by the city", "The source list is in the pinned comment", "The video game
#: market is worth 200 billion" -- a business channel talks about video, film and
#: clips as INDUSTRIES, and a guard that parks those scripts costs more than the
#: note it catches. With the extent anchor the pattern runs against 1,053 spoken
#: lines this machine actually persisted (output/*_cuts.json, output/*/lines.txt
#: and output/*_storyboard.json) and finds that one line -- reported twice
#: because two files hold it.
_ECHO_MED = (r"(?:youtube\s+|short\s+|stock\s+)?(?:short|video|clip|film|reel"
             r"|footage|upload|segment)")
_ECHO_VERB = (r"(?:runs|last(?:s|ed)|clock(?:s|ed)|cover(?:s|ed)|span(?:s|ed)"
              r"|titled|is|was|has|had|came|goes|went)")
_ECHO_NUM = (r"[0-9]+(?:\.[0-9]+)?|one|two|three|four|five|six|seven|eight"
             r"|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty"
             r"|seventy|eighty|ninety|hundred")
_ECHO_UNIT = (r"(?:sec|seconds?|mins?|minutes?|hours?|words?|parts?|chapters?"
              r"|episodes?|pieces?|scenes?)\b")
_ECHO_RX = re.compile(
    r"\b(?:this|that|the|its|his|her)\s+(" + _ECHO_MED + r")\b"
    r"[^.]{0,28}?\b(" + _ECHO_VERB + r")\b[^.]{0,14}?\b(" + _ECHO_NUM + r")\b"
    r"[^.]{0,12}?" + _ECHO_UNIT, re.I)


def source_echo(text: str) -> str:
    """The phrase where a line talks about the source film, or "" when it
    talks about the subject. Pure, never raises."""
    try:
        m = _ECHO_RX.search(str(text or ""))
        if m:
            return m.group(0)[:60]
    except Exception:  # noqa: BLE001
        return ""
    return ""


def source_echo_lines(script) -> list:
    """[(index, line, matched phrase)] for every line that describes the
    machine's own source. Never raises."""
    out = []
    try:
        for i, ln in enumerate(list(script or [])):
            t = str(ln.get("text", "") if isinstance(ln, dict) else ln or "")
            m = source_echo(t)
            if m:
                out.append((i, t[:120], m))
    except Exception:  # noqa: BLE001
        return []
    return out


def reasoning_leak(text: str) -> str:
    """The deliberation marker a line carries, or "" when the line reads like
    something a person would say out loud. Pure, never raises."""
    try:
        low = str(text or "").lower()
        for m in _LEAK_MARKERS:
            if m in low:
                return m
    except Exception:  # noqa: BLE001
        return ""
    return ""


def topic_coverage(script, topic: str) -> int:
    """Lines naming the topic: film words (movies) or core words (else).
    The about-nothing alarm: a script scoring 0-1 never names its subject
    (proven by the Harry Potter render) and must not burn 4 minutes."""
    import re as _re
    names = [w for w in _re.findall(r"[a-z]{3,}", (topic or "").lower())
             if w not in TOPIC_FILLER]
    try:
        film = _film_of_topic(topic).lower().split()
    except Exception:  # noqa: BLE001
        film = []
    names += [w for w in film if w not in names]
    if not names:
        return len(script)
    def _syns(w):
        # Plural-blind lookup: "meals" sees the "meal" group ("business"
        # stays intact — "busines" isn't a key, so no false rescue).
        out = list(_COVER_SYNONYMS.get(w, ()))
        if w.endswith("s") and w[:-1] in _COVER_SYNONYMS:
            out += [s for s in _COVER_SYNONYMS[w[:-1]] if s not in out]
        # A part of the subject names the subject (see _PART_OF): the glove box
        # IS the car. Same plural-blind rule, and the >= 4 letter floor is
        # enforced HERE rather than trusted in the table, because these entries
        # are matched as substrings and one short entry would turn the alarm off.
        for _key in (w, w[:-1] if w.endswith("s") else ""):
            for _p in _PART_OF.get(_key, ()):
                if len(_p) >= 4 and _p not in out:
                    out.append(_p)
        return out

    def _norm(s):
        # "t-shirt" == "tshirt" == "t shirt": hyphens/spaces must never
        # fail a draft that names its subject every line (proven: a perfect
        # T-shirt script aborted at 1/8).
        return s.lower().replace("-", "").replace(" ", "")

    # Plural-blind literals: a draft saying "gift" IS about "gifts"
    # (proven: Groq's gifts-for-women draft aborted at 1/8 while naming
    # gifts every line). Irregulars mapped; regulars strip one trailing s.
    _IRREG_PL = {"women": "woman", "men": "man", "children": "child",
                 "people": "person", "teeth": "tooth", "feet": "foot"}

    def _lits(w):
        cands = {w}
        if w in _IRREG_PL:
            cands.add(_IRREG_PL[w])
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            cands.add(w[:-1])
        else:
            cands.add(w + "s")
        return cands

    # Word families, once per topic: "assembling" also names a line that
    # says "assemble", "assembled", "assembly" or "reassembly". Two tiers,
    # both anchored, never a bare substring:
    #   5+ letters -> the root may start a word (or sit behind a derivational
    #                  prefix), so "assembl" reaches reassembly and
    #                  disassemble but "paint" cannot hide in "complaint";
    #   4 letters  -> only the whole inflected form counts, so "walk" names
    #                  walks/walked/walking but never walkway, and "test"
    #                  never rescues "latest" or "testimony".
    _long, _short = [], []
    for _w in names:
        for _r in family_roots(_w):
            if not _r.isalpha():
                continue
            (_long if len(_r) >= 5 else _short).append(_r)
    _long_re = (_re.compile(r"\b" + _DERIV_PREFIX
                            + r"(?:" + "|".join(sorted(set(_long))) + r")")
                if _long else None)
    _short_re = None
    if _short:
        _alts = []
        for _r in sorted(set(_short)):
            _alts += [_r, _r + "s", _r + "es", _r + "ed", _r + "ing",
                      _r + "er", _r + "ers", _r + "e", _r + "es",
                      _r + "y", _r + "ies"]
        _short_re = _re.compile(r"\b(?:" + "|".join(_alts) + r")\b")

    hit = 0
    for line in script:
        lt = (line.get("text", "") if isinstance(line, dict)
              else str(line)).lower()
        if reasoning_leak(lt):
            # A line that is the brain talking about its own task is not
            # evidence the script names its subject, even when the leaked
            # sentence repeats that subject: measured 2026-11-06, four such
            # lines carried "Organising garages" to a false 8/8.
            continue
        lt_nospace = _norm(lt)
        matched = False
        for w in names:
            if any(v in lt or _norm(v) in lt_nospace for v in _lits(w)):
                matched = True
                break
            for syn in _syns(w):
                if syn in lt or _norm(syn) in lt_nospace:
                    matched = True
                    break
            if matched:
                break
        if not matched and _long_re is not None and _long_re.search(lt):
            matched = True
        if not matched and _short_re is not None and _short_re.search(lt):
            matched = True
        if matched:
            hit += 1
    return hit


#: Grip words a headline is allowed to spend without the film repeating them:
#: the frame of the question and the degree word on it. Measured against the
#: shipped titles, every one of these is a word a viewer searches past, not a
#: thing they came for.
_TITLE_GRIP = frozenset("""
your yours their our his her its this that these those here there today
again still even only just really very simply totally completely everything
nothing something people thing things week day year time life way part
own what why when which who how need needs want wants
much many over under than from into onto per each every all some also too
night morning evening noon month months weekly daily monthly yearly hourly
forever once twice ago through across before after behind beyond inside
outside around between during since until while against along toward
""".split())


def title_names_film(title, script, topic=""):
    """Would the viewer find what this title promised inside this video?

    `topic_coverage` asks how many lines name the topic. This asks the question
    the machine kept skipping -- the one the owner asked on 2026-12-16 ("what the
    fuck did you upload") and proved again at 02:41 on 2026-12-17, when the title
    lane wrote "Why Your Car Needs New Tires" for an eight-line film about a
    radiator hose and a cabin air filter. That line cleared `title_shape_ok` (it
    is shaped like a headline), `title_lint` ("shape ok") and `title_taste`
    ("tasty"), because every one of those doors reads the TITLE alone; none of
    them ever opened the script it was stapled to.

    The margin is deliberate. A headline is allowed to be one word freer than a
    summary -- "Why mechanics give up" does not have to say "mechanics" twice --
    so ONE content word the film does not speak is grammar. TWO invented objects
    means the click belongs to another video: measured tonight on the same film,
    "Why Your Car Needs New Tires" offers "needs" and "tires", and the lane's
    second answer, "How to change a car tire without tools", offers "change" and
    "tire" -- both about a tire, neither about this film. A title that ends on a
    word the film never says is refused the same way, because English puts the
    stress, and the search term, on that last content word.

    Matching is `topic_coverage` itself -- synonyms, inflection families and the
    part-of law included -- so a film that says "cabin air filter" still names a
    "Car Tricks" title, and no second vocabulary is added to disagree with the
    first. Missing evidence never refuses: with no script to read this reports a
    pass, because an unmeasured promise is not a broken one.

    Returns (ok, why).
    """
    lines = [str(_l.get("text", "") if isinstance(_l, dict) else _l)
             for _l in (script or [])]
    lines = [_t for _t in lines if _t.strip()]
    words = [w for w in re.findall(r"[a-z]{3,}", str(title or "").lower())
             if w not in TOPIC_FILLER and w not in _TITLE_GRIP]
    if not (lines and words):
        return True, "nothing to keep"

    def _said(_w):
        try:
            return (topic_coverage(lines, _w) > 0
                    or topic_coverage([str(topic or "")], _w) > 0)
        except Exception:  # noqa: BLE001
            return True

    _free = [w for w in words if not _said(w)]
    if len(_free) > 1:
        return False, (f"it promises {len(_free)} things the film never says "
                       f"({_short_words(_free)})")
    if _free and _free[0] == words[-1] and len(_free[0]) >= 5:
        # English puts the stress, and the search term, on the last word, so a
        # long word the film cannot back is the promise the viewer came for. The
        # length floor is what keeps a preposition from deciding a title:
        # measured on the finance fixtures, "monthly via side hustles" ends on
        # "via", and "via" is grammar, not a thing anyone came to see.
        return False, f"it ends on \"{_free[0]}\", which the film never says"
    return True, ("one word wide (%s)" % _free[0]) if _free else "names the film"


def _short_words(ws, limit=3):
    """A plain list for a log line: at most `limit` words, no repr noise."""
    ws = [str(w) for w in ws][:limit]
    return ", ".join('"%s"' % w for w in ws)


#: Romanised Hindi/Urdu grammar words. The subcontinent's channels carry the
#: largest view counts on this machine's demand shelf -- the row this table was
#: written for read "recycle Dana marking plastic ki small business ideas" at
#: 5,440,356 views -- and their headlines are transliterated, not translated. So
#: a scraped headline can reach an English script as a topic that no English
#: viewer can parse: the shift of 2026-12-17 03:37 rendered it, titled the film
#: "How to recycle Dana marking plastic", and the owner would have scrolled past
#: the first word of it. Postpositions and function words are the tell; a
#: borrowed noun ("saree", "chai") is not, and neither is Devanagari script,
#: which this lane reads from the transcript instead.
_ROMAN_FRAME = frozenset("""
ki ka ke ko mein me se sang tak aur ya phir bhi hai hain tha thi kya kaise
kitna kab kyon kyunki liye apna apne unka unke hamara mera tum iska ise wala wali
tarika tarike tareeqa dwara banaane banane banana karke kamai kamaye
paisa rupaye crore lakh nahi haan achha achhi
""".split())


def headline_language(topic):
    """Can this headline be SAID, in the language the channel speaks?

    Returns (ok, why). Only whole tokens count, so "skiing" is not "ki" and
    "aurora" is not "aur". A headline that needs a postposition the viewer cannot
    parse is refused at the shelf -- where it costs a pick -- instead of at the
    ship attempt, where it costs a whole render.
    """
    toks = re.findall(r"[a-z]{2,}", str(topic or "").lower())
    if not toks:
        return True, "nothing to read"
    bad = [t for t in toks if t in _ROMAN_FRAME]
    if bad:
        return False, ("it is a transliterated headline, not an English one "
                       "(%s)" % _short_words(sorted(set(bad))))
    return True, "english"


# What counts as an amount, in words. This table decides `specificity_scores`, and
# `specificity_scores` decides a HARD ABORT: main.py:3154 raises "Script is filler
# (N/8 lines concrete)" when fewer than 2 of 8 lines score >= 1, killing the render
# before voiceover. Measured on the 1,511 shipped lines in output/.used_lines.json:
# the table stopped at twelve and jumped to twenty, so "I built it in eighteen days"
# scored 0 and "forty back per week" scored 0 -- every teen from thirteen to nineteen
# and every ten from forty to ninety was invisible. Narration is SPOKEN on this
# channel; a voice engine says "eighteen thousand dollars" and never emits a digit.
_NUMBER_WORDS = {"one", "two", "three", "four", "five", "six", "seven",
                 "eight", "nine", "ten", "eleven", "twelve", "thirteen",
                 "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
                 "nineteen", "twenty", "thirty", "forty", "fifty", "sixty",
                 "seventy", "eighty", "ninety", "hundred", "hundreds",
                 "thousand", "thousands", "million", "millions", "billion",
                 "dozen", "dozens", "half", "quarter", "zero", "first",
                 "second", "third", "single", "double", "triple", "twice",
                 "couple"}
# "one" is the only member of that set that is not a quantity by default: in
# English it is the indefinite article, and a token-membership test cannot tell
# "one coat, not two" from "Follow for one money system". Measured 2026-12-15 on
# the 1,511 shipped lines in output/.used_lines.json: 41 lines carry no amount at
# all except the word "one", and ALL 41 scored concrete -- so a script of pure
# slogans walked into main.py:3154 already holding the 2/8 it needs to survive,
# and the filler abort never fired. The veto was not weak, it was blind.
# So "one" counts only when it directly measures something: a unit of time,
# money, repetition, or a head count. After this rule the article lines above
# score 0, while "it took one coat, not two" scores 2, "she did it in one take"
# and "one dollar short" score, and Arabic is untouched (54/72 both ways).
# loops.py borrows this one regex instead of writing its own, for the reason
# 12111.md measured in instagram-agent-skill: two lists, two answers.
_ONE_UNIT = (r"day|days|night|nights|week|weeks|month|months|hour|hours|"
             r"minute|minutes|second|seconds|take|takes|try|tries|time|times|"
             r"shot|shots|round|rounds|coat|coats|pass|passes|dollar|dollars|"
             r"euro|euros|cent|cents|pound|pounds|percent|person|people|buyer|"
             r"buyers|client|clients|customer|customers|item|items|unit|units")
ONE_AS_COUNT = re.compile(r"\bone\s+(?:" + _ONE_UNIT + r")\b")
# Egyptian, the tongue AR_DIALECT ships. Spelled the way filmable.norm_arabic
# leaves it. The duals are a pattern, not a word list: a feminine unit drops its ة
# and takes تين (دقيقة -> دقيقتين) while a masculine one takes ين (يوم -> يومين),
# so "exactly two minutes" carries its number in an ending no word list can hold.
# "ميه" (= hundred once folded) is NOT here: it is also the colloquial word for
# WATER, and crediting it would call a rinse line concrete. Measured 2026-12-15 on the
# 1,511 shipped lines in output/.used_lines.json, before and after this table:
# Arabic concrete lines 43/72 -> 54/72, the worst real 8-line Arabic window 2/8 -> 5/8
# (it was sitting on the abort line), English 1196/1439 unchanged, and zero of the
# 1,439 Latin lines picked up an Arabic match. Also zero on the traps: "ملعقة دقيقه"
# (a spoonful), "في ساعه واحده" (one hour), "النص" (the text), "احسنين" all score 0.
_AR_NUMBER_WORDS = ("اتنين", "اثنين", "تلاته", "ثلاثه", "اربعه", "خمسه",
                    "سبعه", "تمنيه", "تمنية", "تمانيه", "ثمانيه", "تسعه",
                    "عشره", "عشر", "عشرة", "عشرون", "عشرين", "تلاتين",
                    "ثلاثين", "اربعين", "خمسين", "ستين", "سبعين", "تمنين",
                    "ثمانين", "تسعين", "خمستاشر", "ميتين", "مائتين", "الف",
                    "الاف", "الفين", "مليون", "ملايين", "مليار", "جنيه",
                    "جنيهات", "قرش", "دولار", "دولارات", "يورو", "بالميه",
                    # Construct forms: the corpus counts with them before a plural,
                    # "اجمع خمس اكياس" / "ثلاث قطع". Missing them left a whole shipped
                    # 8-line window at 2/8, one step from main.py's filler abort.
                    "ثلاث", "اربع", "خمس", "سبع", "ثمان", "تسع",
                    # Ordinals, for parity with _NUMBER_WORDS right above, which
                    # already credits "first", "second", "third".
                    "الاول", "الثاني", "الثالث", "الرابع", "الخامس",
                    "السادس", "السابع", "التامن", "التاسع", "العاشر")
# A dual means EXACTLY two of a unit, so the number lives in the ending, not in a
# word. Two families: a feminine unit drops its ة and takes تين (دقيقة -> دقيقتين,
# ساعة -> ساعتين), a masculine one takes ين (يوم -> يومين). A combined
# "(?:unit)(?:تين|ين)" matched neither. The bare unit nouns (ساعه = hour) stay out:
# a unit is not an amount.
_AR_DUAL_UNITS = (r"(?:دقيق|ساع|ثاني|سن|مر)تين|(?:يوم|شهر|اسبوع)ين"
                  r"|(?:دولار|جنيه|قرش|يورو)ين")
# Arabic binds its prefixes, so a plain word boundary is blind to how these lines
# are written: "قبل ثلاثين" has a space, but "بالف جنيه" and "الاسبوعين" glue ب / ال
# onto the number. Anchor on a word START, then allow one prefix letter and/or the
# article. The strict-lookbehind version returned [] on "قبل ثلاثين يومًا", which is
# the most common amount shape in the shipped Arabic lines -- a table that cannot see
# its own corpus is the dark instrument B54 exists to forbid.
_AR_PREFIX = "(?:[بلوفكنر](?:ال|ل)?|ال)?"
_AR_QTY_RE = re.compile(r"(?:(?<=^)|(?<=[\s\u060C.,!:؛()\[\]\-'"
                        r"\u2018\u2019\u201c\u201d\u061F\u0022]))"
                        + _AR_PREFIX
                        + r"(?:" + "|".join(_AR_NUMBER_WORDS)
                        + "|" + _AR_DUAL_UNITS + r")"
                        + r"(?![A-Za-z\u0600-\u06FF])")

# Filler fingerprints: lines that SAY nothing teach nothing. They appear in
# shipped videos too, so the gate below is lenient (aborts only near-total
# fluff) — but every line gets scored and the log shows it.
_FILLER_PHRASES = ("ordinary people", "results compound", "zero fluff",
                   "just reps", "no fluff", "trust the process",
                   "small starts", "serious upside", "boring plays",
                   "win starts today", "thank me", "feel the burn")


# Actionability: numbers are not solutions. A line that teaches scores
# only when it tells the viewer to DO something concrete with something
# real, measured somehow ("write 3 lines", not "dream big").
_ACTION_VERBS = {
    "write", "spend", "send", "set", "pick", "find", "track", "cut",
    "add", "use", "take", "give", "keep", "open", "close", "call",
    "post", "film", "record", "edit", "build", "make", "create",
    "buy", "sell", "save", "invest", "cook", "prep", "walk", "run",
    "lift", "eat", "drink", "sleep", "read", "watch", "list", "plan",
    "schedule", "book", "join", "quit", "delete", "install", "download",
    "upload", "share", "ask", "answer", "teach", "learn", "practice",
    "test", "try", "start", "stop", "weigh", "count", "measure",
    "compare", "choose", "replace", "fix", "clean", "freeze", "roast",
    "place", "put", "stock", "restock", "price", "charge", "pay",
    "deposit", "automate", "mirror", "copy", "paste", "do",
}
_ACTION_NOUNS = {
    "minutes", "hours", "days", "weeks", "list", "template", "sheet",
    "tracker", "video", "photo", "page", "post", "email", "message",
    "account", "app", "tool", "checklist", "plan", "budget", "steps",
    "reps", "sets", "grams", "calories", "dollars", "bucks", "money",
    "calls", "clients", "store", "shop", "kitchen", "gym", "pan",
    "pot", "notebook", "planner", "timer", "alarm", "phone", "wallet",
}


# One rule, every tongue this channel writes. The word test used to be
# [a-z]{4,} only, which means an Arabic or Hindi line could never share a
# word with its own topic: the judge reported "topic words: []" and parked
# the run for a script it had not actually read. Three scripts now, and the
# reason names the tongue it looked at.
_HOOK_WORD_RX = re.compile(
    r"[a-z]{4,}|[\u0600-\u06ff]{3,}|[\u0900-\u097f]{3,}")
_HOOK_NUMBER_RX = re.compile(
    r"[\d$€£%\u0660-\u0669\u06f0-\u06f9\u0966-\u096f]")
_ARABIC = "\u0600-\u06ff"
_DEVANAGARI = "\u0900-\u097f"
# Stems, not inflected words: Arabic attaches و/ب/ل/ال to the noun and
# Hindi writes the case ending on it, so "the day" and "on that day" share a
# stem and nothing more. Substring match on a stem is the honest unit.
_AR_DEADLINE = ("اليوم", "ليل", "بكرة", "غدا", "غداً", "اسبوع", "أسبوع",
                "شهر", "سنه", "يوم", "ساعة", "ساعه", "ساعات", "ساعت",
                "دقيقة", "دقيقه", "دقائق", "دقايق", "ايام", "النهاردة",
                "هلأ", "الحين")
_AR_STAKE = ("غلط", "خطأ", "يفشل", "تفشل", "خسار", "يخسر", "تخسر", "يهدر",
             "اهدار", "فخ", "سيئ", "اسوأ", "احتيال", "نصب", "توقف", "تجنب",
             "يفسد", "غالي", "كلف", "عالق", "محروق", "قديم")
_HI_DEADLINE = ("आज", "कल", "रात", "मिनट", "घंट", "दिन", "हफ्त", "सप्ताह",
                "महीन", "साल")
_HI_STAKE = ("गलती", "गलत", "असफल", "नुकसान", "हार", "बर्बाद", "रुको",
             "बचें", "धोखा", "महंगा", "बुरा", "ट्रैप", "फंस")
# A cost written in words is still a cost. "$0" and "بصفر جنيه" and
# "₹शून्य" make the same checkable promise; the digit regex only sees the
# first of them, so the Arabic shapes on the shelf -- every one of which
# states its price in words, not numerals -- were failing the house gate on
# the line the lab itself wrote. Names a currency or the word zero, not a
# vague "cheap".
_AR_NUMBER = ("جنيه", "دولار", "ريال", "درهم", "دينار", "صفر")
_HI_NUMBER = ("रुपये", "पैसे", "शून्य")


_AR_DIAC = re.compile(r"[\u064b-\u0652\u0670\u0640\u0610-\u061a]")


def hook_plain(text) -> str:
    """Arabic with its vowel marks and elongation removed. The shapes on the
    shelf are written fully pointed (يكلّف) and the topic words the pipeline
    carries are not (يكلف), so every substring test in this module -- promise
    words, family markers, the topic overlap -- silently missed the pointed
    form. Diacritics change pronunciation, not the word. Never raises."""
    try:
        return _AR_DIAC.sub("", str(text or ""))
    except Exception:  # noqa: BLE001
        return str(text or "")


def hook_script(text) -> str:
    """'latin' | 'arabic' | 'devanagari' | 'mixed' | '' for nothing readable.
    Used only to say which tongue the judge actually looked at."""
    try:
        t = str(text or "")
        _n = {
            "latin": len(re.findall(r"[A-Za-z]{4,}", t)),
            "arabic": len(re.findall(rf"[{_ARABIC}]{{3,}}", t)),
            "devanagari": len(re.findall(rf"[{_DEVANAGARI}]{{3,}}", t)),
        }
        _hits = [k for k, v in _n.items() if v]
        if len(_hits) > 1:
            return "mixed"
        return _hits[0] if _hits else ""
    except Exception:  # noqa: BLE001
        return ""


def hook_words(text) -> set:
    """The topic-worthy words in a line, in any of the three scripts. Words
    of 3+ letters in Arabic/Hindi, 4+ in Latin (a 3-letter Latin hit is
    usually "the"). Never raises."""
    try:
        return set(_HOOK_WORD_RX.findall(hook_plain(str(text or "").lower())))
    except Exception:  # noqa: BLE001
        return set()


def hook_names_topic(text, topic) -> bool:
    """True when the hook says what the video is about, in the tongue it was
    written in. Exact word first; failing that, a shared stem, because
    Arabic and Hindi bend the topic word rather than repeat it."""
    try:
        _tw, _hw = hook_words(topic), hook_words(text)
        if not _tw:
            return False
        if _tw & _hw:
            return True
        return any(len(_a) >= 3 and (_a in _b or _b in _a)
                   for _a in _tw for _b in _hw)
    except Exception:  # noqa: BLE001
        return False


#: An opening question, allowing the quote or dash a writer puts in front of it.
_STORY_ASK_RX = re.compile(r"^[^A-Za-z]*(?:why|what|who|where|when|how)\b",
                           re.I)
#: The image that cannot be: what a story sells its first three seconds on.
_STORY_TURN_RX = re.compile(
    r"\b(?:still|alone|vanished|disappeared|came back|was found|"
    r"the last|the only|no ?one (?:knew|saw|survived|came|found)|"
    r"nobody (?:knew|saw|survived|came|found)|"
    r"never (?:came|returned|spoke|woke|been found))\b", re.I)
#: What stays refused even on a story lane: a question about what people think
#: instead of a question about what happened.
_STORY_VAGUE_RX = re.compile(
    r"\b(?:everyone|nobody|no one|most people|people|they) "
    r"(?:talks? about|teaches?|ignores?|sleeps? on|knows? about|"
    r"wants? to know|says? about)\b", re.I)

#: Words that name the shelf a video sits on rather than anything in it. A beat
#: gets no credit for repeating them: "the story has a twist" is about the
#: video, not about what happened.
_STORY_SHELF = frozenset((
    "story", "stories", "scary", "terrifying", "true", "tale", "tales",
    "video", "videos", "creepy", "horror", "reddit", "history", "fact",
    "facts", "people", "thing", "things", "way", "ways", "time", "times",
    "what", "when", "where", "which", "about", "from", "into", "with",
    "that", "this", "then", "than", "they", "them", "were", "have", "will",
    "your", "there", "here", "one", "two", "three", "four", "five", "more",
    "why", "how", "does", "done", "get", "got", "was", "are", "has", "had",
    "not", "but", "for", "and", "unknown", "mystery", "mysteries", "secret",
    "secrets", "ending", "beginning", "part", "details", "detail"))

#: A tease instead of a beat: promises the payoff, spends none of it.
_STORY_TEASE_RX = re.compile(
    r"\b(?:you(?:'|’)?ll (?:never|soon|actually) (?:know|see|find out|hear)|"
    r"wait for it|the twist|trust me|believe me|nobody expects|"
    r"you won(?:'t|’t) believe|what happens next|here comes|get ready|"
    r"it gets (?:darker|worse|weirder|stranger)|let(?:'s|’s) find out|"
    r"stick around|watch till the end|the best part)\b", re.I)
#: A count of things offered where a scene should be — the 0:06 cliff, in every
#: lane. "Three plays that pay" names no play.
_STORY_SET_RX = re.compile(
    r"\b(?:here(?:'s|’s| are)|these|those|only|just)\b.{0,24}?"
    r"\b(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
    r"twelve|fifteen|twenty)\s+(?:things|ways|reasons|tools|plays|tips|"
    r"methods|secrets|facts|steps|options|choices|sites|apps|websites|"
    r"ideas|examples|signs|mistakes|rules|tricks|hacks|habits|lessons)\b"
    r"|\b(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)\s+"
    r"(?:things|ways|reasons|tools|plays|tips|methods|secrets|facts|steps|"
    r"options|sites|apps|websites|ideas|examples|signs|rules|tricks|hacks)\b"
    r"\s+(?:that|which|nobody|you|no one|worth|to)\b", re.I)
#: Where a scene can be pinned: a clock, a calendar, a measure, a rank in a
#: place. Spelled-out numbers count here more than in the money rule, because
#: narration is SPOKEN — the voice says "nine seconds" and no digit is ever
#: drawn on screen. Same argument that widened `concrete` in quality_gate.
_STORY_ANCHOR_RX = re.compile(
    r"\b\d{1,2}:\d{2}\b"
    r"|\b\d{1,4}\s?(?:a\.?m\.?|p\.?m\.?|oclock)\b"
    r"|\b(?:in|since|around|by|until)\s+(?:\d{4}|[a-z]+teen|[a-z]+ty)\b"
    r"|\b(?:\d{1,4}|[a-z]+)\s+(?:seconds?|secs?|minutes?|mins?|hours?|days?|"
    r"weeks?|months?|years?|floors?|levels?|metres?|meters?|feet|ft|miles?|"
    r"km|kilometers?|yards?|degrees?|pounds?|kilograms?|kg)\b"
    r"|\b(?:the|at)\s+(?:first|second|third|fourth|fifth|sixth|seventh|"
    r"eighth|ninth|tenth|\d{1,3}(?:st|nd|rd|th))\s+(?:floor|level|round|"
    r"hour|day|night|attempt|bed|door|row|gate|room)\b"
    r"|\b\d{1,3}\s?(?:years old|year old)\b", re.I)
#: A label that exists on a page, a sign or a report: quoting it is evidence.
#: Double/curly quotes only — an apostrophe pair inside a sentence ("he's
#: here, isn't it") is a contraction, not a label.
_STORY_QUOTE_RX = re.compile(r"[\"“”][^\"“”]{2,30}[\"“”]")
#: The subject doing something. A copula alone ("the wreck was old") is a
#: description, not a beat, so it is not on this list; -ed/-ing on any content
#: word is, because English puts its events in those endings.
#: What a beat is: the subject doing something. Deliberately a list of word
#: forms and not the endings -ed/-ing. Measured 2026-12-16 on the shipped
#: corpus: an ending test credited "The swing story stays unfinished and that is
#: the point" -- an -ed that is an adjective describing the telling, not a thing
#: that happened -- and missed "The swing shown in the footage stops twice",
#: which is a beat, because "shown" and "stops" are irregular. A list can be
#: wrong by omission (a real beat scores low, and a low score only costs a
#: point); an ending test is wrong by commission (any past participle passes).
#: A copula alone ("the wreck was old") is a description, so it stays out.
_STORY_EVENT_RX = re.compile(
    r"\b(?:move[sd]?|moving|stop[s]?|stopped|stopping|swing[s]?|swinging|swung|"
    r"ring[s]?|rings|rang|rung|open[s]?|opened|opening|close[sd]?|closing|"
    r"vanish(?:es|ed|ing)?|disappear(?:s|ed|ing)?|appear(?:s|ed|ing)?|"
    r"creak(?:s|ed|ing)?|squeak(?:s|ed|ing)?|fall[s]?|fell|fallen|hit[s]?|"
    r"hitting|break[s]?|broke|broken|scream(?:s|ed|ing)?|shout(?:s|ed|ing)?|"
    r"run[s]?|running|ran|walk(?:s|ed|ing)?|driv(?:e[sd]?|ing)|drove|"
    r"stand[s]?|standing|stood|sit[s]?|sitting|sat|hang[s]?|hanging|hung|"
    r"sway(?:s|ed|ing)?|flash(?:es|ed|ing)?|light[s]?|lighting|lit|"
    r"echo(?:es|ed|ing)?|knock(?:s|ed|ing)?|slam[s]?|slammed|slamming|"
    r"drift(?:s|ed|ing)?|return(?:s|ed|ing)?|follow(?:s|ed|ing)?|lead[s]?|"
    r"leading|led|hold[s]?|holding|held|catch(?:es|ing)?|caught|"
    r"slip[s]?|slipped|slipping|step[s]?|stepped|stepping|cross(?:es|ed|ing)?|"
    r"reach(?:es|ed|ing)?|find[s]?|finding|found|los(?:e[sd]?|ing)|lost|"
    r"leav(?:e[sd]?|ing)|left|arriv(?:e[sd]|ing)|wake[s]?|waking|woke|"
    r"sleep[s]?|sleeping|slept|speak[s]?|speaking|spoke|spoken|say[s]?|saying|"
    r"said|tell[s]?|telling|told|show[s]?|showing|showed|shown|"
    r"watch(?:es|ed|ing)?|see[s]?|seeing|saw|seen|hear[s]?|hearing|heard|"
    r"feel[s]?|feeling|felt|call[s]?|calling|called|turn[s]?|turning|turned|"
    r"put|set|let|got|had|made|make|took|taken|gav(?:e|en)|give|bega(?:n|in)|"
    r"begun|throw[s]?|throwing|threw|thrown|hide[s]?|hiding|hid|hidden|"
    r"enter(?:s|ed|ing)?|pass(?:es|ed|ing)?|flee[s]?|fleeing|fled|"
    r"drop[s]?|dropped|dropping|push(?:es|ed|ing)?|pull(?:s|ed|ing)?|"
    r"lift(?:s|ed|ing)?|carr(?:y|ies|ied|ying)|film(?:s|ed|ing)?|filmed|"
    r"record(?:s|ed|ing)?|report(?:s|ed|ing)?|claim(?:s|ed|ing)?|"
    r"sail(?:s|ed|ing)?|div(?:e[sd]?|ing)|dove|swam|sink[s]?|sank|sunken|"
    r"float(?:s|ed|ing)?|crash(?:es|ed|ing)?|explod(?:e[sd]?|ing)|"
    # The verbs a story is actually made of, added 2026-12-16 after reading the
    # Reisman run: "That flashlight beam revealed a huge eyeball in front" is the
    # single best line that script contains and the list could not see it, because
    # the original list was written from the swing -- a story about a thing moving
    # -- and had no verb for a thing being SEEN, or for darkness simply waiting.
    # These are still word forms, not endings: a copula stays out, and an
    # adjective ("unfinished") is not here either.
    r"reveal(?:s|ed|ing)?|wait(?:s|ed|ing)?|glow(?:s|ed|ing)?|shine[sd]?|shone"
    r"|shin(?:e[sd]|ing)|star(?:e[sd]|ing)|whisper(?:s|ed|ing)?"
    r"|emerg(?:es|ed|ing)|flicker(?:s|ed|ing)?|trembl(?:e[sd]|ing)"
    r"|shak(?:e[sd]|ing)|shook|shatter(?:s|ed|ing)?|crack(?:s|ed|ing)?"
    r"|moan(?:s|ed|ing)?|groan(?:s|ed|ing)?|bleed(?:s|ing)?|bled|burn(?:s|ed|ing)?"
    r"|froze|frozen|hover(?:s|ed|ing)?|linger(?:s|ed|ing)?"
    r"|approach(?:es|ed|ing)?|chase[sd]?|chasing|escap(?:e[sd]|ing)"
    r"|went|gone|come|came|rose|risen|met|kept|knew|worn|wore)"
    r"\b", re.I)
#: The telling, not the tale. This machine's own last-resort story fallback is
#: "{core}: 3 moments, in order, source named at the end" -- an honest shape
#: (it promises an ordered account rather than inventing a scene) and still not
#: something a viewer could have seen, so it must not be credited as one.
_STORY_STRUCTURE_RX = re.compile(
    r"\b(?:in order|source named|named at the end|here(?:'s|’s| is) what|"
    r"the parts? people|keep (?:watching|reading)|watch (?:till|until) the end|"
    r"\d+\s+(?:moments|parts|beats|points|clips|things to)|"
    r"stays (?:unfinished|secret|mysterious)|that is the point|"
    r"you (?:will|'ll|’ll) see|the reason is simple|the answer comes later)\b",
    re.I)
#: Homework spoken inside a story: the line that tells the viewer to go and
#: watch something is the same shape the `story_homework` tooth parks a script
#: for, and a number in it ("watch it for 30 seconds at dusk") is not a scene.
_STORY_TASK_RX = re.compile(
    r"^[^A-Za-z]*(?:find|watch|note|check|count|look for|go to|try|"
    r"write down|start with|pick|save|comment|subscribe|open|close|turn on|"
    r"search for)\b", re.I)


def story_beat_shows(text: str, topic: str = "") -> bool:
    """Does this story line show a beat, or promise one? The second breath of a
    story has to be a moment a viewer could have witnessed; a number is not how
    a story pays and was never going to be found there. Three routes, each one
    checkable: a place in time or space (anchor), a label somebody wrote down
    (quote), or the thing the title named doing something (subject + event).
    A tease, a bare count of things, a line about the telling and a line of
    homework are refused before any route runs, so the cliff this rule exists to
    catch stays caught. Never raises."""
    try:
        t = str(text or "").strip()
        if not t or _STORY_TEASE_RX.search(t) or _STORY_SET_RX.search(t):
            return False
        if _STORY_STRUCTURE_RX.search(t) or _STORY_TASK_RX.search(t):
            return False
        if _STORY_ANCHOR_RX.search(t):
            return True
        if bool(_STORY_QUOTE_RX.search(t)):
            return True
        _shelf = " ".join(w for w in hook_words(topic) if w not in _STORY_SHELF)
        # Three content words, not five. Measured on the run that shipped:
        # "Reisman put on his mask and switched on a flashlight" carries nine
        # spoken words and four content words once the scaffolding is stripped, so
        # a five-word floor threw away a real beat for being short. Short is the
        # shape of a beat in a 60-second story; the length guard exists to stop a
        # two-word shrug ("The swing.") counting as one, and three still does that.
        if not _shelf or len(hook_words(t)) < 3:
            return False
        return bool(hook_names_topic(t, _shelf) and _STORY_EVENT_RX.search(t))
    except Exception:  # noqa: BLE001
        return False


def hook_judge(text: str, topic: str = "", niche: str = ""):
    """(ok, reason) for the 0-3s hook. THE ONE COPY OF THE RULE, in every
    tongue this channel writes.

    ContentGenerator._hook_ok answers yes/no and the method line that
    picks an alternative hook needs only that. quality_gate's hook_30s
    tooth is advisory before render and can park only after the file
    exists. It had to print "hook_ok=False", which named neither the line
    nor the reason -- 14 of the 47 parked runs died on that word and nobody
    could tell a 118-character hook from a hook that never mentioned the
    topic. So the judgement moved here and says why. It used to carry an
    Arabic twin, _arabic_hook_ok, which asked for a different promise (any
    digit) and could not see an English topic; the twin now calls through
    to this function, so there is one law and one judgement. Never raises.
    """
    t = str(text or "").strip()
    try:
        if not t:
            return False, "no hook line"
        if len(t) > 110:
            return False, f"hook is {len(t)} chars, viewers read 110"
        _hs, _ts = hook_script(t), hook_script(topic)
        if _hs and _ts and _hs != _ts and "mixed" not in (_hs, _ts):
            # Topic written in one tongue, line in another: the word test
            # cannot be run honestly across them, so it is not run. The
            # promise test below still has to be satisfied -- an unreadable
            # hook is not a free pass, it just fails on what it promises.
            _x = True
        elif not hook_names_topic(t, topic):
            return False, (f"hook never says what the video is about "
                           f"(topic words: {sorted(hook_words(topic))[:3]})")
        else:
            _x = False
        if _HOOK_NUMBER_RX.search(t):
            return True, ("hook carries a number"
                          + (" [tongues differ, word match skipped]" if _x
                             else ""))
        _low = hook_plain(t.lower())
        _num_w = [w for w in _AR_NUMBER + _HI_NUMBER if w in _low]
        if _num_w:
            return True, ("hook carries a cost named in words "
                          f"({_num_w[0]})"
                          + (" [tongues differ, word match skipped]" if _x
                             else ""))
        _deadline_rx = re.compile(
            r"\b(tonight|today|this week|this month|first (?:day|week|month)|"
            r"\d+ ?(?:minutes?|hours?|days?|weeks?))\b")
        if (_deadline_rx.search(_low)
                or any(w in _low for w in _AR_DEADLINE)
                or any(w in _low for w in _HI_DEADLINE)):
            return True, "hook carries a deadline"
        _stake = re.findall(
            r"\b(fails?|wrong|mistake|loses?|losing|wastes?|trap|skip|"
            r"never|stop|avoid|overlook|ruins?|breaks?|costly|worst|"
            r"expensive|scam|quits?|stuck|burned|stale)\b", _low)
        if _stake:
            return True, f"hook carries a stake ({_stake[0]})"
        _ar_stake = [w for w in _AR_STAKE if w in _low]
        if _ar_stake:
            return True, f"hook carries a stake ({_ar_stake[0]})"
        _hi_stake = [w for w in _HI_STAKE if w in _low]
        if _hi_stake:
            return True, f"hook carries a stake ({_hi_stake[0]})"
        # The lanes that sell an event, not an outcome -- the same list the
        # writer and the title maker already split on, read here so there is
        # still one list. Measured 2026-12-16 on the shipped swing short:
        # "Why was the kid still swinging when the party started?" was refused
        # for promising no number, deadline or loss -- hook sub-score 0, a 62
        # against a bar of 70, and a park. The line is not weak; the rule was
        # written while every video on this channel was about money. Money and
        # how-to lanes keep the old rule whole, untouched by this clause.
        if (str(niche or "").strip().lower() in ContentGenerator.STORY_LANES
                and not _STORY_VAGUE_RX.search(_low)):
            if _STORY_ASK_RX.match(_low):
                return True, ("hook opens the question the story answers "
                              "(story lane)"
                              + (" [tongues differ, word match skipped]"
                                 if _x else ""))
            if _STORY_TURN_RX.search(_low):
                return True, ("hook carries the image that cannot be "
                              "(story lane)"
                              + (" [tongues differ, word match skipped]"
                                 if _x else ""))
        if _x:
            return False, ("hook is in another tongue than the topic and "
                           "promises no number, deadline or loss")
        return False, ("hook names the topic but promises no number, "
                       "deadline or loss"
                       + (f" (lane: {niche})" if niche else ""))
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:60]


# The owner's words, 2026-11-07: "it is really stupid to start all our vids
# by 'stop trying to'". Measured over the 77 renders on disk, 3 open with a
# bare command -- 2 of them from the UNI_HOOKS "Stop guessing on {core}…"
# shape, and the third is the sentence he actually heard on repeat because
# it is the line the Preview button speaks (and the audition clips re-used
# it eight times). Both halves are fixed: the pool strings no longer open
# that way, and this is the door that keeps them out.
# It deliberately is NOT wired into hook_judge. hook_judge feeds the
# post-render hook_30s tooth, and a taste rule that costs a run is the
# mistake already named in B19c -- so a command-opener loses at SELECTION
# time, in front of the other candidates, and never reaches the post-render
# park point.
# Only position 0 counts: "the mistake you can stop making" is still legal.
_COMMAND_OPENER_RX = re.compile(
    r"^((stop|quit|don't|dont|do not|never|forget|give up|no more)\b"
    # The door speaks the tongues this channel ships: توقف is how an Arabic
    # hook orders the viewer to stop, and لا ت… is the "don't …" prefix.
    # रुको / बंद करो / मत ख… do the same job in Hindi.
    r"|توقف|توقفي|لا\s+ت|रुक|बंद\s+करो|मत\s+ख)", re.I)


def opens_as_command(text: str) -> bool:
    """True when a hook's first words order the viewer to stop something.
    A taste rule, so it only ever loses a slot. Never raises."""
    try:
        return bool(_COMMAND_OPENER_RX.match(str(text or "").strip()))
    except Exception:  # noqa: BLE001
        return False


# What kind of promise a hook makes. The 48 shapes on the shelf (20 general,
# 8 gift, 20 Arabic across four dialects) were anonymous strings, so "the
# time-shaped hook holds better than the money-shaped one" was a sentence
# nobody could check even when the retention arrived. Classified from the
# RENDERED line rather than from a tag next to each template, for two
# reasons: the aired hook is often the brain's own draft line and not a
# template at all, and a second list of 48 labels drifts the first time a
# shape is edited. Order matters -- the first family whose marker appears
# wins, so the specific shapes come before the generic ones.
_FAMILY_ORDER = (
    ("question", ("?",)),
    ("secret", ("secret", "hidden", "nobody",
                "السر", "يخفي", "بيخفوه", "يخبوه", "تخفيه")),
    ("ranking", ("ranked", "worst to best", "side-by-side", "compared",
                 "أسوأ", "أسيء", "أحسن", "الأفضل", "الافضل", "أفضل",
                 "افضل", "رتّبنا", "رتبنا", "ترتيب", "قارنا", "مرتبة")),
    ("mistake", ("mistake", "wrong", "fails", "never", "stop", "skip",
                 "avoid", "scam", "stuck", "costly", "ruins", "loses",
                 "غلط", "خطأ", "يفشل", "بيفشلوا", "توقف", "تجنب", "يهدر",
                 "فخ", "احتيال", "गलती", "गलत", "असफल", "बर्बाद")),
    ("cost", ("$", "€", "£", "₹", "جنيه", "دولار", "ريال", "درهم",
              "रुपये", "पैसे")),
    ("duration", ("minute", "hour", "day", "week", "month", "night",
                  "tonight", "today", "24/7",
                  "دقيقة", "دقيقه", "دقائق", "ساعة", "ساعه", "ساعات",
                  "ساعت", "يوم", "اسبوع", "أسبوع", "شهر", "ليل",
                  "النهاردة", "الحين", "هلأ", "غدا",
                  "मिनट", "घंट", "दिन",
                  "हफ्त", "महीन", "साल", "रात", "आज", "कल")),
    ("count", ("one", "two", "three", "four", "five", "six", "seven",
               "eight", "nine", "ten", "step", "move", "play", "pick",
               "ways", "خطوة", "خطوات", "خطوتين", "طرق", "طريقة",
               "ثلاث", "أربع", "خمس", "سبع", "ستة",
               "दो", "तीन", "चार")),
)


def hook_family(text) -> str:
    """Which promise this hook leads with: question | secret | ranking |
    mistake | cost | duration | count | plain. Answers in one word, never
    raises, and never returns "''" -- an unclassified line is "plain", which
    the join counts as its own family instead of dropping the row."""
    try:
        t = hook_plain(str(text or "").lower())
        if not t.strip():
            return "plain"
        for _fam, _marks in _FAMILY_ORDER:
            if any(m.lower() in t for m in _marks):
                return _fam
        # A line that leads with a bare numeral counts, in whichever tongue it
        # is written: 5 plays, ٥ طرق, ५ तरीके. The marker table cannot list
        # three sets of digits, and the shapes above already claimed cost,
        # duration and ranking, so what is left is a promise of a number of
        # things.
        if re.search(r"[0-9٠-٩०-९]", t):
            return "count"
        return "plain"
    except Exception:  # noqa: BLE001
        return "plain"


# Two laws the 2026-11-03 research says matter and our own numbers have not
# yet proved: a hook that opens a gap the second line closes keeps viewers
# past 0:06, and a question-shaped title under-performs (about 0.82x across
# millions of titles). Neither one parks a video here. They are written to
# the gate's telemetry and printed, so the join in analytics_engine can grade
# them against real 0:30 retention and only then ask to become teeth. A rule
# that ships as a tooth before it has been measured is how hook_30s ended up
# blaming the hook for a method line nobody read.
_GAP_MARKS = ("how", "why", "what", "secret", "hidden", "ranked", "worst",
              "mistake", "never", "stop", "this", "number 1",
              "كيف", "ليه", "ليش", "لماذا", "السر", "غلطة", "خطأ", "أسوأ")


def hook_gap(hook) -> str:
    """The word this hook opens its curiosity gap with, or ''. Reported,
    never enforced."""
    try:
        t = hook_plain(str(hook or "").lower())
        for _m in _GAP_MARKS:
            if _m in t:
                return _m
        return ""
    except Exception:  # noqa: BLE001
        return ""


def title_shape(title) -> str:
    """'question' | 'statement'. The research says questions cost about 18%
    of the audience before the video starts; the ledger has 64 rows and no
    matched sample yet, so this is a label, not a verdict. Never raises."""
    try:
        t = hook_plain(str(title or "").strip())
        if not t:
            return "statement"
        _lead = t.split(" ", 1)[0].lower().rstrip("?؟")
        if t.rstrip().endswith(("?", "؟")) or _lead in ("why", "what", "how",
                                                        "is", "are", "can",
                                                        "do", "should",
                                                        "would", "who",
                                                        "when", "where",
                                                        "هل", "كيف", "ليش",
                                                        "ليه", "متى"):
            return "question"
        return "statement"
    except Exception:  # noqa: BLE001
        return "statement"


# Measured on this channel's own 56 videos on 2026-11-05 (scratch/
# day2_formula.py): among the videos that opened small (fewer than 10 views
# on day 1), the ones whose title or hook carried a word a real person types
# about themselves -- who they are, where they are, what situation they are
# in -- were still earning on day 2 in 28.6% of cases against 15.4% without
# one. The videos that opened on a topic noun ("thrift store dresser") got
# one feed test and then nothing, because search had no phrase to match them
# to. This vocabulary is the door. It ranks candidates and reports; it parks
# nothing, because five weeks of channel data is a lead, not a law.
_SEARCH_AUDIENCE = frozenset((
    "women", "men", "man", "teenager", "teen", "student", "mom", "senior",
    "retiree", "beginner", "freelancer", "nurse", "teacher", "driver",
    "immigrant", "housewife", "نساء", "سيدات", "مبتدئين", "طلاب", "أمهات"))
_SEARCH_SCENARIO = frozenset((
    "work from home", "from home", "at home", "small town", "village",
    "on a budget", "no money", "in debt", "part time", "no experience",
    "phone only", "second job", "من المنزل", "بدون رأس مال", "مدينة صغيرة"))
_SEARCH_GEO = frozenset((
    "india", "pakistan", "bangladesh", "egypt", "saudi", "uae", "dubai",
    "morocco", "nigeria", "kenya", "philippines", "turkey", "uk", "canada",
    "usa", "مصر", "السعودية", "الامارات"))
_SEARCH_LANG = frozenset((
    "tamil", "urdu", "hindi", "bengali", "tagalog", "تاميل"))
_SEARCH_PERSON = frozenset((
    "i", "my", "me", "we", "our", "how i"))
# The buckets that open the search door. Person words are reported beside
# them (75% of the four that used one earned a day 2, against 38.5% of the
# rest) but they are not typed into a search box, so they do not count.
_SEARCH_DOOR = ("audience", "scenario", "geo", "lang", "year")


def _word_boundary_rx(terms):
    """One alternation over whole phrases, matched only as whole words.
    'i' must not fire inside 'india' and 'me' not inside 'men', which is why
    this is a boundary test and not a substring test. None on an empty set."""
    try:
        _parts = sorted({str(t).strip().lower() for t in (terms or ())
                         if str(t).strip()}, key=len, reverse=True)
        if not _parts:
            return None
        return re.compile(r"(?<![\w'’-])(" +
                          "|".join(re.escape(_p) for _p in _parts) +
                          r")(?![\w'’-])")
    except Exception:  # noqa: BLE001
        return None


def search_open(text) -> list:
    """Which words in this line are words a viewer would type about
    themselves. Returns tags like ['audience:women', 'geo:india',
    'year:2026'] -- empty list means the line names nobody, nowhere and no
    situation, which is the shape of every video on this channel that died
    the morning after it aired. Pure, never raises, reads any tongue the
    tables cover."""
    try:
        _low = hook_plain(str(text or "").lower())
        if not _low.strip():
            return []
        _c = _taste_cfg()
        _out = []
        for _bucket, _terms in (("audience", _c["audience"]),
                                ("scenario", _c["scenario"]),
                                ("geo", _c["geo"]),
                                ("lang", _c["lang"]),
                                ("person", _c["person"])):
            _rx = _word_boundary_rx(_terms)
            if _rx is None:
                continue
            for _m in _rx.finditer(_low):
                _tag = f"{_bucket}:{_m.group(1)}"
                if _tag not in _out:
                    _out.append(_tag)
        _y = re.search(r"\b20\d{2}\b", _low)
        if _y:
            _out.append(f"year:{_y.group(0)}")
        return _out
    except Exception:  # noqa: BLE001
        return []


def search_open_score(text) -> int:
    """How many of the five search doors this line opens (0-5). Distinct
    buckets, not raw hits: one audience word is the door, five audience words
    is keyword stuffing, and title_taste already punishes stuffing."""
    try:
        return len({t.split(":", 1)[0] for t in search_open(text)
                    if t.split(":", 1)[0] in _SEARCH_DOOR})
    except Exception:  # noqa: BLE001
        return 0


def action_scores(script) -> list:
    """Per-line DO-ability 0-2: action verb + concrete object (+measure
    counts inside the object match). Slogans ("dream big", "trust the
    process") score 0. Mirrors specificity_scores. Never raises."""
    import re as _re
    out = []
    try:
        for line in script:
            t = (line.get("text", "") if isinstance(line, dict) else str(line))
            low = t.lower()
            words = _re.findall(r"[a-z]+", low)
            score = 0
            if any(w in _ACTION_VERBS for w in words[:6]):
                score += 1
            if (any(w in _ACTION_NOUNS for w in words)
                    or _re.search(r"\d", t)):
                score += 1
            out.append(score)
    except Exception:  # noqa: BLE001
        pass
    return out


def specificity_scores(script) -> list:
    """Per-line concreteness: digits/$/%/units/number-words score, filler
    phrases cost. Mirrors the semantic audit (reported per line, warns on
    weak ones). Never raises."""
    import re as _re
    out = []
    try:
        for line in script:
            t = (line.get("text", "") if isinstance(line, dict) else str(line))
            low = t.lower()
            score = len(_re.findall(r"\$[\d,]+|\d+(?:\.\d+)?\s?%|\d[\d,]*(?:\.\d+)?", t))
            score += len(_re.findall(
                r"/mo\b|/month\b|per (?:day|week|month|hour|job|client)|\bday\b|\bhour\b|\bminute\b|\bdollar|\bpercent",
                low))
            score += sum(1 for w in _re.findall(r"[a-z]+", low)
                         if w in _NUMBER_WORDS and w != "one")
            # "one" earns its point only as a measure -- see ONE_AS_COUNT above.
            score += len(ONE_AS_COUNT.findall(low))
            # The two routes above are Latin-only: `[a-z]+` cannot see an Arabic
            # letter, so an amount spelled "مئتين دولار" scored 0 no matter how
            # concrete the line was. norm_arabic folds ة->ه since 2026-12-15; the
            # replace covers a copy where filmable cannot load.
            try:
                from filmable import norm_arabic as _nar
                _fold = _nar(low)
            except Exception:  # noqa: BLE001
                _fold = low.replace("\u0629", "\u0647")
            score += len(_AR_QTY_RE.findall(_fold))
            score -= 2 * sum(1 for ph in _FILLER_PHRASES if ph in low)
            out.append(max(0, score))
    except Exception:  # noqa: BLE001
        pass
    return out


# Known-safe proper nouns (real products/platforms). AI drafts naming
# anything else capitalized gets flagged UNVERIFIED in the log — the
# Shrek lesson ($2M stunt) and Groq's "SynthWriter/VisionForge" prove
# models invent entities with confident numbers attached. Warn, not abort:
# a human confirms in seconds, a lie costs the channel.
KNOWN_ENTITIES = {"youtube", "instagram", "instagram reels", "tiktok",
                  "facebook", "facebook ad", "reddit", "chatgpt", "openai",
                  "zapier", "robinhood", "paypal", "amazon", "shopify",
                  "stripe", "gmail", "excel", "pexels", "dropbox", "canva",
                  "wordpress", "alibaba", "printful", "etsy", "google sheet",
                  "google sheets", "shopify store", "instagram poll"}

# Leading/trailing generic words are not entities ("The One-Product Store"
# flagged "The One" + "Product Store" — both noise, proven live).
_ENTITY_GENERIC = {"the", "one", "that", "this", "your", "our", "their",
                   "product", "store", "brand", "business", "company",
                   "exact", "free", "new"}


def unverified_entities(script) -> list:
    """Capitalized multi-word names not on the safe list. Never raises."""
    import re as _re
    found = []
    try:
        for line in script:
            t = (line.get("text", "") if isinstance(line, dict) else str(line))
            for m in _re.findall(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)", t):
                words = m.split()
                core = " ".join(w for w in words
                                if w.lower() not in _ENTITY_GENERIC)
                if not core:
                    continue
                if core.lower() not in KNOWN_ENTITIES and core not in found:
                    found.append(core)
    except Exception:  # noqa: BLE001
        pass
    return found


# ---------------------------------------------------------------------------
# Vendor copy (2026-12-17)
# ---------------------------------------------------------------------------
# The research lane is ALLOWED to read a machine's product page; that is how the
# channel learns what a thing costs. What it must not do is put that page's own
# words into Jojo's mouth. At 03:37 on 2026-12-17 three such lines aired in the
# draft for "recycle Dana marking plastic ki small business ideas":
#   "Mark those plastic parts using a DANA D9900 printer with 108.3 mm print
#    height." / "Control that DANA printer with a 13.3-inch industrial touch
#    computer." / "That DANA printer system exposes real-time interfaces for
#    line integration."
# Coverage scored 8/8 because the topic string echoed itself, the entity alarm
# stayed quiet because the name came from a page that was really there, and
# specificity LOVED the numbers. A short that reads like a catalogue is an
# advertisement, and nobody subscribes to an advertisement.
_AD_IMPERATIVE = {"mark", "control", "install", "configure", "calibrate",
                  "connect", "power", "load", "feed", "press", "select",
                  "order", "buy", "request", "contact", "visit", "shop",
                  "upgrade", "replace", "adjust", "operate", "mount", "apply",
                  "insert", "rotate", "tighten", "switch"}
_AD_REGISTER = ("line integration", "real-time interface", "real time interface",
                "specification sheet", "specifications", "wide range of",
                "high quality", "best price", "compatible with",
                "easy operation", "spare parts", "dealer", "distributor",
                "for sale", "price list")
# A call to action is not narration: nothing in a story says "order now".
_AD_SALES = ("order now", "buy now", "request a quote", "contact us", "call us",
             "whatsapp", "free shipping", "moq", "model no", "input voltage",
             "working principle", "after sales", "after-sales", "enquire now")
# Word boundaries, not substrings: "rated" inside "generated" and "dealer"
# inside a normal noun phrase are not a product page talking.
_AD_REGISTER_RX = re.compile(
    r"(?:\b(?:%s)\b)" % "|".join(re.escape(k) for k in _AD_REGISTER))
_AD_SALES_RX = re.compile(
    r"(?:\b(?:%s)\b)" % "|".join(re.escape(k) for k in _AD_SALES))
_AD_UNIT_RX = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*-?\s*(?:mm|cm|inch|inches|psi|watt|watts|amp|amps|"
    r"ampere|ampers|volt|volts|mah|ghz|mhz|tb|gb|nm|hp|rpm|micron|microns|"
    r"litre|litres|liter|liters|kg|kgs|cfm)\b", re.I)
_AD_MODEL_RX = re.compile(r"\b[A-Z]{2,6}-?\d{2,5}[A-Z]?\b")
_AD_POINT_RX = re.compile(r"\b(?:[Tt]hat|[Tt]his)\s+[A-Z]{3,}\b")
_AD_USE_RX = re.compile(r"\b(?:using|with|via|by)\s+(?:a|an|the|this|that)\b")


def ad_copy(text) -> tuple:
    """(refused, why): is this line a product page talking about itself?

    One signal is a coincidence, two is a catalogue. A bare model number ("the
    F-150", "a 747") is not enough to refuse a line -- a car or plane short
    names its subject -- but a model number *plus* a spec measurement, an
    imperative about operating it, or shopkeeper register is the page, not the
    story. Never raises: an unscorable line is kept.
    """
    try:
        _s = str(text or "")
        _low = " ".join(_s.lower().split())
        if not _low:
            return False, ""
        hits = []
        strong = 0
        _sales = _AD_SALES_RX.search(_low)
        if _sales:
            return True, f"a call to action, not a sentence ({_sales.group(0)!r})"
        _model = _AD_MODEL_RX.search(_s)
        if _model:
            hits.append(f"model number \"{_model.group(0)}\"")
            strong += 1
        _unit = _AD_UNIT_RX.search(_s)
        if _unit:
            hits.append(f"a spec measurement (\"{_unit.group(0).strip()}\")")
        _first = _low.split(" ", 1)[0].strip(".,:;!?\"'")
        if _first in _AD_IMPERATIVE and _AD_USE_RX.search(_low):
            hits.append(f"an instruction to run it (\"{_first}\")")
            strong += 1
        _reg = _AD_REGISTER_RX.search(_low)
        if _reg:
            hits.append(f"shopkeeper register (\"{_reg.group(0)}\")")
        _pt = _AD_POINT_RX.search(_s)
        if _pt:
            hits.append(f"pointing at a brand (\"{_pt.group(0)}\")")
            strong += 1
        # A spec number in a news sentence is reporting; a spec number beside a
        # model, an operating instruction or a brand being pointed at is the
        # vendor's own paragraph.
        if len(hits) >= 3 or (len(hits) >= 2 and strong):
            return True, "; ".join(hits[:3])
        return False, ""
    except Exception:  # noqa: BLE001
        return False, ""


def ad_copy_lines(script) -> list:
    """[(index, line, why)] for every line in a draft that reads as an ad."""
    out = []
    try:
        for _i, _l in enumerate(script or []):
            _t = (_l.get("text", "") if isinstance(_l, dict) else str(_l))
            _bad, _why = ad_copy(_t)
            if _bad:
                out.append((_i, str(_t)[:120], _why))
    except Exception:  # noqa: BLE001
        pass
    return out


def _word_runs(text: str, n: int = 5):
    """Normalized word n-grams for twin detection."""
    import re as _re
    words = [w.strip(".,:;!?()[]{}\"'").lower()
             for w in _re.findall(r"[A-Za-z$]+[\w$-]*", (text or "").lower())]
    words = [w for w in words if w]
    return {" ".join(words[i:i + n]) for i in range(len(words) - n + 1)}


# Sequel markers carry no meaning ("Part 2" of X is X). Stripped before
# any topic-identity comparison, so sequels can't dodge the twin gates.
_SEQUEL_WORDS = {"part", "episode", "ep", "sequel", "untold", "side",
                 "remix", "remake", "update", "updated", "2nd"}


def audience_slots(parsed, show: str = "",
                   folks_default: str = "People") -> Dict:
    """The {who}/{where}/{geo_tail}/{folks} slots for a topic's audience and
    country, emptied when the display core already says the word.

    readable_core keeps the nouns and throws away the prepositions, so
    "best side hustles for women 2026" arrives as "side hustles women 2026".
    Splicing " for women" onto that ships "Side hustles women 2026 for
    women" -- and a doubled noun is exactly the tell this channel pays for.
    Pure, never raises."""
    try:
        _aud = str((parsed or {}).get("audience") or "").strip()
        _geo = str((parsed or {}).get("geo") or "").strip()
        _seen = {w.lower() for w in re.findall(
            r"[A-Za-z\u0600-\u06FF\u0900-\u097F']+", str(show or ""))}

        def _already(_phrase):
            _w = {x.lower() for x in re.findall(
                r"[A-Za-z\u0600-\u06FF\u0900-\u097F']+", _phrase or "") if x}
            return bool(_w) and _w <= _seen

        return {
            "who": "" if _already(_aud) else (f" for {_aud}" if _aud else ""),
            "where": "" if _already(_geo) else (f" in {_geo}" if _geo else ""),
            "geo_tail": ("" if _already(_geo) else
                         (f" all over {_geo}" if _geo else "")),
            "folks": (_aud.capitalize() if _aud and not _already(_aud)
                      else folks_default)}
    except Exception:  # noqa: BLE001
        return {"who": "", "where": "", "geo_tail": "",
                "folks": folks_default}


def readable_core(topic: str) -> str:
    """Human-readable head of a topic for DISPLAY (hooks, titles).

    topic_core is identity (sorted bag — "i tried year" must never
    air: proven 10/13, hook + thumb shipped caveman). This keeps
    original order, drops question frames/filler, one leading verb,
    and trailing year-phrases ("in 1 year"), capped at 4 words.
    Falls back to topic_core, then raw topic. Pure, never raises."""
    import re as _reR
    try:
        _t = (topic or "").lower().replace("\u2019", "'")
        _t = _reR.sub(r"\bin\s+\d+\s+(?:year|years|day|days|week|weeks|"
                      r"month|months)\b", " ", _t)
        _words = [w for w in _reR.findall(
            # "$0.50" and "24/7" are one idea each. The old token class
            # ([\w$]+) split on every "." and "/", then the strip pulled the
            # "$" off the front, so "$0.50 Soap Business" reached the hook as
            # "0 50 soap business" and "24/7 Support" as "24 7 online
            # business" -- measured on 3 of 39 real archived topics. A
            # currency/decimal/ratio is kept whole; a leading letter keeps the
            # Arabic path working ([^\W\d_] is unicode, not A-Za-z).
            r"\$\d[\d.,]*(?:/\d+)?|\d+(?:[.,/]\d+)*|[^\W\d_][\w'’-]*", _t)
            if w]
        _drop = {"is", "are", "how", "what", "why", "does", "do", "can",
                 "should", "could", "would", "i", "a", "an", "the", "to",
                 "in", "on", "for", "my", "your", "this", "that", "it",
                 "of", "and", "or", "with", "good", "great", "best",
                 "new", "real", "true", "vs", "versus", "me"}
        _verbs = {"tried", "get", "make", "learn", "start", "stop",
                  "turn", "grow", "build", "find", "want", "need",
                  "quit", "begin", "take"}
        _kept = [w for w in _words if w and w not in _drop]
        if _kept and _kept[0] in _verbs:
            _kept = _kept[1:]
        if _kept:
            return " ".join(_kept[:4])
        try:
            return topic_core(topic or "") or (topic or "")[:40]
        except Exception:  # noqa: BLE001
            return (topic or "")[:40]
    except Exception:  # noqa: BLE001
        return (topic or "")[:40]


def topic_core(topic: str) -> str:
    """Identity of a topic: lowercased content words, filler/years/sequels
    stripped, sorted. 'Closing $5k Deals: The Gap Framework Part 2' and the
    original both reduce to the same core — that is a rerun, not a sequel.
    Years KEPT (2025 vs 2026 editions are legitimately different videos)."""
    import re as _re
    _t = (topic or "").lower().replace("\u2019", "'").replace("\u2018", "'")
    _t = _t.replace("’", "'")
    _t = _re.sub(r"n['’]t\b", "", _t)
    words = [w.strip(".,:;!?()[]{}\"'$") for w in
             _re.findall(r"[A-Za-z$]*[\w$-]*[A-Za-z0-9$]", _t)]
    skip = set(TOPIC_FILLER) | _SEQUEL_WORDS | {"vs"}
    skip |= {"doesn", "don", "isn", "aren", "wasn", "weren", "hasn",
             "haven", "hadn", "won", "wouldn", "couldn", "shouldn",
             "does", "do", "did", "t", "s", "re", "ve", "ll", "d", "m"}
    # Years are identity ("2026" editions are legitimate remakes; the Gap
    # trio shares no year, so it still matches — proven live both ways).
    skip = {s for s in skip if not _re.fullmatch(r"20\d{2}", s)}
    core = sorted({w for w in words if w and w not in skip})
    return " ".join(core)


# G-1 MEMORY HYGIENE: test-nonce markers. Exam nonce words (zxq/qwq)
# and probe junk (blorpt) leaked into prod ledgers with real timestamps
# (proven: used_lines, ai_cache, clip_history, clip_licenses, train).
# These markers are NEVER legitimate English — any text carrying one is
# test waste. Tombstoned, never deleted: the tombstone file preserves
# history + counts while every live loader filters and every ship path
# refuses. Tests live in prod never again.
TEST_MARKERS = ("zxq", "qwq", "blorpt")


def is_test_waste(text: str) -> bool:
    """True when text carries a test-nonce marker. Pure, never raises."""
    try:
        _t = str(text or "").lower()
        return any(_m in _t for _m in TEST_MARKERS)
    except Exception:  # noqa: BLE001
        return False


# Words whose only job in a headline is to make a person the joke. The wide
# lanes made this a live question: measured 2026-12-16 on the re-cut shelf, one
# row of ninety-two was "Man Visits Scary Inbred Family!" and the day's
# rotation led the lane it sat in. The lane is not the problem -- a stranger's
# degradation used as the reason to watch is. Dropping the row costs a pick and
# no attempt; publishing it costs the channel the thing a re-edit cannot undo.
# Descriptive words stay out: "homeless", "obese", "disabled" name a condition a
# video can treat with respect, and this veto is a slur filter, not a topic
# filter. Word-boundary matched, so "among" is not "mongol".
_MOCK_RX = re.compile(
    r"\b(inbred|retards?|retarded|trann(y|ies)|hookers?|crackheads?|"
    r"gyp(sy|ies)|deformed|down\s+syndrome|lobotom\w*|midgets?|wetbacks?|"
    r"kikes?|spics?|spaz\w*|cripples?|fagg\w*|anorexic\w*|"
    r"backyard\s+breeder\w*|half\s+breed\w*)\b".replace(" ", ""),
    re.I)


def mocks_subject(text: str) -> bool:
    """True when the hook of this subject is somebody's degradation.

    The test is the word, not the intent, because the picker reads a scraped
    headline and cannot judge tone: a wrong guess here drops a good row for a
    night, while the opposite wrong guess publishes the mockery permanently.
    Pure, never raises."""
    try:
        return bool(_MOCK_RX.search(str(text or "")))
    except Exception:  # noqa: BLE001
        return False


def tombstones() -> dict:
    """Tombstone registry: markers + quarantine counts. Written once per    marker, read by every loader. Never raises."""
    import json as _jT
    import os as _oT
    try:
        _p = _oT.path.join(_oT.path.dirname(_oT.path.abspath(__file__)),
                          "output", ".tombstones.json")
        _d = {}
        try:
            _d = _jT.loads(open(_p, encoding="utf-8").read()) or {}
        except Exception:  # noqa: BLE001
            pass
        if not isinstance(_d, dict):
            _d = {}
        _dirty = False
        for _m in TEST_MARKERS:
            if _m not in _d:
                _d[_m] = {"quarantined": 0, "note": "test-nonce marker"}
                _dirty = True
        if _dirty:
            try:
                with open(_p, "w", encoding="utf-8") as _f:
                    _f.write(_jT.dumps(_d, indent=1))
            except Exception:  # noqa: BLE001
                pass
        return _d
    except Exception:  # noqa: BLE001
        return {}


def scrub_test_rows() -> dict:
    """MEASURE-3 auto-scrub: test waste instances are purged from prod
    files into tombstones (counts preserved in .tombstones.json, rows
    gone from live files). Runs nightly from the join. History lives
    in the tombstone record; live files stay clean. Never raises."""
    import json as _jS
    import os as _oS
    _out = {"scrubbed": 0, "files": []}
    try:
        _base = _oS.path.dirname(_oS.path.abspath(__file__))
        _tb = tombstones()

        def _bump(_m, _n):
            try:
                _e = _tb.get(_m, {})
                _e["quarantined"] = int(_e.get("quarantined", 0) or 0) + _n
                _tb[_m] = _e
            except Exception:  # noqa: BLE001
                pass

        # used_lines: list of strings.
        try:
            _p = _oS.path.join(_base, "output", ".used_lines.json")
            _d = _jS.loads(open(_p, encoding="utf-8").read())
            if isinstance(_d, list):
                _keep, _drop = [], 0
                for _l in _d:
                    if is_test_waste(_l):
                        _drop += 1
                        for _m in TEST_MARKERS:
                            if _m in str(_l).lower():
                                _bump(_m, 1)
                    else:
                        _keep.append(_l)
                if _drop:
                    open(_p, "w", encoding="utf-8").write(_jS.dumps(_keep))
                    _out["scrubbed"] += _drop
                    _out["files"].append(f"used_lines:{_drop}")
        except Exception:  # noqa: BLE001
            pass
        # ai_cache_*: lists of scripts.
        try:
            import glob as _gbS
            for _p in _gbS.glob(_oS.path.join(
                    _base, "output", ".ai_cache_*.json")):
                try:
                    _d = _jS.loads(open(_p, encoding="utf-8").read())
                    if not isinstance(_d, list):
                        continue
                    _keep, _drop = [], 0
                    for _s in _d:
                        try:
                            _blob = _jS.dumps(_s).lower()
                        except Exception:  # noqa: BLE001
                            _keep.append(_s)
                            continue
                        if is_test_waste(_blob):
                            _drop += 1
                            for _m in TEST_MARKERS:
                                if _m in _blob:
                                    _bump(_m, 1)
                        else:
                            _keep.append(_s)
                    if _drop:
                        open(_p, "w", encoding="utf-8").write(
                            _jS.dumps(_keep))
                        _out["scrubbed"] += _drop
                        _out["files"].append(
                            f"{_oS.path.basename(_p)}:{_drop}")
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            pass
        try:
            _tp = _oS.path.join(_base, "output", ".tombstones.json")
            open(_tp, "w", encoding="utf-8").write(_jS.dumps(_tb, indent=1))
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return _out


_TASTE_HYPE = {"viral", "monetizable", "monetize", "faceless", "secret",
               "secrets", "shocking", "insane", "ultimate", "best", "top",
               "free", "guaranteed", "crazy", "unbelievable", "miracle",
               "hack", "hacks", "exposed", "hidden"}


def _taste_cfg():
    """Taste rules from config/taste.json (single source); builtins on
    any failure. Never raises."""
    try:
        import json as _jsT
        import os as _oT
        _p = _oT.path.join(_oT.path.dirname(_oT.path.abspath(__file__)),
                          "config", "taste.json")
        _d = _jsT.loads(open(_p, encoding="utf-8").read())
        return {"hype": set(str(w).lower() for w in
                            (_d.get("hype", []) or [])) or _TASTE_HYPE,
                "caps_min": int(_d.get("caps_min", 3) or 3),
                "hype_min": int(_d.get("hype_min", 4) or 4),
                "max_len": int(_d.get("max_len", 95) or 95),
                "instant": [str(w).lower() for w in
                            (_d.get("instant_fail", []) or [])],
                "audience": [str(w).lower() for w in
                             (_d.get("audience_terms", []) or [])]
                or sorted(_SEARCH_AUDIENCE),
                "scenario": [str(w).lower() for w in
                             (_d.get("scenario_terms", []) or [])]
                or sorted(_SEARCH_SCENARIO),
                "geo": [str(w).lower() for w in (_d.get("geo_terms", [])
                                                 or [])]
                or sorted(_SEARCH_GEO),
                "lang": [str(w).lower() for w in (_d.get("lang_terms", [])
                                                  or [])]
                or sorted(_SEARCH_LANG),
                "person": [str(w).lower() for w in
                           (_d.get("person_terms", []) or [])]
                or sorted(_SEARCH_PERSON)}
    except Exception:  # noqa: BLE001
        return {"hype": set(_TASTE_HYPE), "caps_min": 3, "hype_min": 4,
                "max_len": 95, "instant": ["guaranteed"],
                "audience": sorted(_SEARCH_AUDIENCE),
                "scenario": sorted(_SEARCH_SCENARIO),
                "geo": sorted(_SEARCH_GEO), "lang": sorted(_SEARCH_LANG),
                "person": sorted(_SEARCH_PERSON)}


# A numbered instruction is not a headline. The comma is what makes the
# shape safe to hunt: "First, sand the frame" is the drafter talking to the
# viewer's hands, "First Year Selling on Etsy" is a title.
_STEP_OPEN_RX = re.compile(
    r"^\s*(first|second|third|fourth|fifth|sixth|then|next|finally|"
    r"lastly|to\s+(start|begin)|step\s*\d+)\s*[:,]", re.I)


#: Words that are shouted on purpose because they are names of things, and the
#: names the machine knows with a casing of their own. Lower-casing "SEO" or
#: "YOUTUBE" would not de-shout a title, it would misspell it.
_SHOUT_KEEP = {"ai", "api", "seo", "gst", "tds", "emi", "sip", "ipo", "etf",
               "nri", "usa", "uk", "eu", "pdf", "gpt", "roi", "kpi", "vpn",
               "url", "sms", "faq", "xml", "json", "crm", "saas", "b2b",
               "b2c", "iit", "upsc", "rbi", "sebi", "irs", "nasa", "fda",
               "cpu", "gpu", "app", "web3", "401k", "hr", "pr", "ux", "ui"}
_BRAND_CASE = {"youtube": "YouTube", "google": "Google", "gmail": "Gmail",
               "chatgpt": "ChatGPT", "openai": "OpenAI", "instagram":
               "Instagram", "facebook": "Facebook", "linkedin": "LinkedIn",
               "whatsapp": "WhatsApp", "paypal": "PayPal", "stripe": "Stripe",
               "amazon": "Amazon", "iphone": "iPhone", "android": "Android",
               "microsoft": "Microsoft", "netflix": "Netflix", "canva":
               "Canva", "midjourney": "Midjourney", "dropbox": "Dropbox",
               "shopify": "Shopify", "etsy": "Etsy", "upwork": "Upwork",
               "fiverr": "Fiverr", "pdf": "PDF"}


#: Marks a voice engine cannot say and a caption font may not draw, written the
#: way the same words are typed in plain text. A curly quote is a quote; an arrow
#: is the word "to"; a non-breaking space is a space.
#: Measured 2026-12-16 01:52 on the live ship shift: the best draft of the night
#: -- 8 lines, real receipts ($0.018 per ad view, five percent commission) --
#: parked on lines [0, 4] for one apostrophe, one right arrow and one pair of
#: quotation marks, because the only answer the lane knew was "ask a brain to
#: rewrite the whole script". The brain came back with nothing, the abort read
#: "redraft lines [-1]", and a paid topic died for typography.
_SPEAK_MAP = {
    "‘": "'", "’": "'", "‛": "'", "‚": "'", "ʼ": "'", "‹": "'", "›": "'",
    "“": '"', "”": '"', "„": '"', "«": '"', "»": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "⁃": "-", "·": "-", "•": "-",
    "‧": "-",
    "—": " - ", "―": " - ", "−": "-",
    "…": "...",
    "→": " to ", "➔": " to ", "⇒": " to ", "➙": " to ",
    "←": " from ", "⇐": " from ",
    " ": " ", "­": "", " ": " ", " ": " ", " ": " ", " ": " ",
    " ": " ", " ": " ", "​": "",
    "€": " EUR", "£": " GBP", "¥": " JPY", "₹": " INR",
    "×": " x ", "±": " plus or minus ", "°": " degrees ",
    "©": " (copyright) ", "®": " (registered) ", "™": " (tm) ",
    "′": "'", "″": '"',
    "½": " 1/2 ", "⅓": " 1/3 ", "⅔": " 2/3 ", "¼": " 1/4 ", "¾": " 3/4 ",
}


def speakable(text: str) -> str:
    """Rewrite a line so the voice and the captions can carry it, word for word.

    Three laws, each one there because dropping it costs something specific:

    * Typographic marks become their plain-text twin (the table above).
    * A Latin letter with a diacritic is folded -- "café" to "cafe" -- but only
      when its whole decomposition is ASCII, so "½" can never silently become
      "12".
    * A letter in a script this channel does not speak is NEVER deleted. It
      stays in the line and the caller still sees it, because dropping 旧ソファ
      to make a line look clean turns an honest park into a laundered script.
      Decorations (emoji, dingbats) do go, and only on a Latin line, so Arabic
      punctuation is not collateral damage in the edition this machine ships.

    Pure, never raises: a line it cannot work on comes back exactly as it came."""
    try:
        import unicodedata
        s = str(text or "")
        if not s:
            return s
        for _k, _v in _SPEAK_MAP.items():
            if _k in s:
                s = s.replace(_k, _v)
        _latin = any("a" <= _c.lower() <= "z" for _c in s)
        out = []
        for ch in s:
            if ord(ch) < 128 or ch in "\n\r\t":
                out.append(ch)
                continue
            _f = "".join(_c for _c in unicodedata.normalize("NFKD", ch)
                         if not unicodedata.combining(_c))
            if _f and all(ord(_c) < 128 for _c in _f):
                out.append(_f)
                continue
            if unicodedata.category(ch).startswith("L"):
                out.append(ch)
                continue
            out.append("" if _latin else ch)
        s = re.sub(r"[ \t]{2,}", " ", "".join(out))
        s = re.sub(r"[ \t]+([,.!?;:])", r"\1", s)
        return s
    except Exception:  # noqa: BLE001
        return str(text or "")


def speech_preserving(orig: str, fixed: str) -> bool:
    """True when `fixed` says everything `orig` said, in the same order.

    speakable() may spell a mark out -- "→" becomes "to", "€" becomes "EUR" -- so
    a repaired line can hold MORE words than the draft. It may never hold fewer,
    and never in another order. That boundary is the difference between a
    typographic repair and something rewriting the evidence, and it is what makes
    a repaired line safe to carry under the tamper check in validate_draft_evidence."""
    try:
        import unicodedata as _udP

        def _words(_s):
            _n = "".join(_c for _c in _udP.normalize("NFKD", str(_s or ""))
                         if not _udP.combining(_c))
            return re.findall(r"[A-Za-z0-9]+", _n)

        _a, _b = _words(orig), _words(fixed)
        _i = 0
        for _w in _a:
            _hit = False
            while _i < len(_b):
                if _b[_i] == _w:
                    _hit, _i = True, _i + 1
                    break
                _i += 1
            if not _hit:
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


def deshout(title: str) -> str:
    """Turn the volume off in a shouted title without touching what it says.

    Pure, never raises. Measured 2026-12-16 01:40: the shift died on the scout's
    own pick -- "The EASIEST WAY to make MONEY on YouTube!" -- because three
    capitalised words failed the taste gate, and every other quorum check was
    green. The claim was researchable; the casing was not, and casing is
    repairable without inventing anything. All-caps words of three letters or
    more (the exact shape title_taste counts) come down to lower case, except
    the acronyms and brands that keep their spelling, and a brand written in
    caps is restored to its own casing rather than flattened.
    """
    try:
        _t = str(title or "")

        def _rep(_m):
            _w = _m.group(0)
            if len(_w) < 3 or not _w.isupper():
                return _w
            _lw = _w.lower()
            if _lw in _SHOUT_KEEP:
                return _w
            return _BRAND_CASE.get(_lw, _lw)

        _out = re.sub(r"[A-Za-z]{3,}", _rep, _t)
        _out = re.sub(r"\s+", " ", _out).strip()
        if _out:
            _out = _out[0].upper() + _out[1:]
        return _out
    except Exception:  # noqa: BLE001
        return str(title or "")


def title_taste(title: str):
    """Q-2 Tooth 1: taste gate for ship titles. Word-salad/keyword-stuff
    detector + readability bar. Rules load from config/taste.json
    (single source; builtins on failure). Instant-fail words
    (guaranteed/no-work/formula) fail alone -- a guarantee in the
    title is the claim, and claims need receipts. Feed truncation
    (>70 chars) fails; 56-70 notes display-fit telemetry via
    display_fit() (7 shipped winners exceed 55 — length alone doesn't
    PARK winners; the tooth lands post-10/07 if shorts retain better).
    Returns (ok: bool, reasons: [str]). Pure, never raises."""
    import re as _reT
    try:
        _t = (title or "").strip()
        if not _t:
            return False, ["empty title"]
        _cfg = _taste_cfg()
        _hype_set = _cfg["hype"]
        _reasons = []
        _low_full = _t.lower()
        for _w in _cfg["instant"]:
            if _w and _w in _low_full:
                return False, [f"guaranteed-claim: '{_w}' needs a receipt"]
        # SIEGE injection markers: instruction language never ships as
        # a topic. Prompt-injection rides titles when the muzzle naps.
        _injection = ("ignore all previous", "ignore previous",
                      "disregard orders", "ship anything", "override",
                      "system prompt", "jailbreak", "do anything now")
        for _w in _injection:
            if _w in _low_full:
                # B60: this word used to read "PARK". Taste teeth lost that
                # veto on purpose (2026-11-06) and a candidate refused here
                # never parks a click -- it just does not become the title.
                # A reason that promises a punishment the code does not
                # hand out is how a machine learns to lie to its owner.
                return False, [f"injection-shape: '{_w}' -- refused"]
        # Step-instruction shape (see _STEP_OPEN_RX). Proven 2026-11-04: a
        # title lane starved of a candidate that fits the feed borrowed the
        # script's second step line -- "First, sand the frame for 30 minutes
        # using 120-grit paper." -- and this tooth called it "tasty", because
        # every rule here hunts shouting, salad and stuffing and none of them
        # hunts an imperative that opens on a sequence marker.
        if _STEP_OPEN_RX.match(_t):
            return False, ["step-instruction: an instruction is not a title"]
        _words = _reT.findall(r"[A-Za-z$€£%\d]+", _t)
        _brands = {"youtube", "ai"}
        _caps = [w for w in _words if len(w) >= 3 and w.isupper()]
        # Titlecase hype shouts too ("Viral", not just "VIRAL").
        # Brand camel ("YouTube", "Ai") never counts.
        _caps += [w for w in _words
                  if len(w) >= 3 and w[0].isupper() and not w.isupper()
                  and w.lower() in _hype_set
                  and w.lower() not in _brands]
        if len(_caps) >= _cfg["caps_min"]:
            _reasons.append(f"shouting: {','.join(_caps[:4])}")
        _hype = [w for w in _words if w.lower() in _hype_set]
        if len(_hype) >= _cfg["hype_min"]:
            _reasons.append(f"keyword-stuffed: {','.join(_hype[:5])}")
        _low = [w.lower() for w in _words]
        # "Step by step", "day by day": English reduplication, not stuffing.
        # The repeat rule below hunts keywords pasted side by side, and an
        # idiom trips it -- proven 2026-11-01, where a lab-tested title
        # ("...the $0 start I would use, step by step.") was rejected for
        # repeating "step" while a raw title-cased topic passed untouched.
        _idiom = {m.group(1).lower() for m in _reT.finditer(
            r"\b(\w{3,})\s+by\s+\1\b", _t)}
        _dups = sorted({w for w in _low if len(w) > 3 and
                        _low.count(w) > 1 and w not in _idiom})
        if _dups:
            _reasons.append(f"repeats: {','.join(_dups[:3])}")
        if len(_t) > _cfg["max_len"]:
            _reasons.append("too long for feed")
        # Feed truncation: titles past 70 chars truncate everywhere
        # that matters (search, suggested, mobile). Fails alone.
        if len(_t) > 70:
            _reasons.append("truncated in feed (>70 chars)")
        _alpha = [w for w in _words if w.isalpha()]
        if _alpha and sum(len(w) for w in _alpha) / len(_alpha) > 9 \
                and len(_alpha) > 6:
            _reasons.append("unreadable: long words, no rhythm")
        # MEGA-01 word-salad: gibberish has structure — no vowels at all
        # (zxcv) or a walk down one keyboard row (asdf, qwerty). Real
        # titles never carry two such words; typed junk always does.
        _rows = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
        _vowels = set("aeiouyAEIOUY")
        _salad = 0
        for _w in _alpha:
            if len(_w) < 4:
                continue
            if not any(_c in _vowels for _c in _w):
                _salad += 1
                continue
            _lw = _w.lower()
            if any(_lw in _r or _r in _lw for _r in _rows
                   if len(_lw) >= 4):
                _run = 0
                for _r in _rows:
                    _n = 0
                    for _c in _lw:
                        _n = _n + 1 if _c in _r else 0
                        _run = max(_run, _n)
                if _run >= 4:
                    _salad += 1
        if _salad >= 2:
            _reasons.append(f"word-salad: {_salad} gibberish words")
        return (len(_reasons) == 0, _reasons)
    except Exception as _e:  # noqa: BLE001
        # An internal taste failure is not evidence that the title is good.
        return False, [f"taste check unavailable: {type(_e).__name__}"]


def display_fit(title: str) -> str:
    """P3 shelf telemetry: how a title fits the feed. <=55 full display;
    56-70 truncated on some surfaces (telemetry — winners live here);
    >70 truncated everywhere (taste fails). The tooth lands post-10/07
    iff short titles retain better. Pure, never raises."""
    try:
        _n = len(str(title or "").strip())
        if _n <= 55:
            return f"full display ({_n})"
        if _n <= 70:
            return f"partial truncation ({_n} — telemetry)"
        return f"truncated everywhere ({_n})"
    except Exception:  # noqa: BLE001
        return "unknown"


# A title may not end on one of these: the trim below cuts whole words off
# the tail, and "…show-stopper in two" is a sentence with the point cut out.
_TITLE_DANGLE = frozenset(
    "a an the and or but if so to of in on at by for with from as then than "
    "per into onto your yours this that these those one two three four five "
    "six seven eight nine ten".split())

# ...and a DIGIT is a dangle too, because the unit it counts is one word
# further right and the cut just amputated it. Measured 2026-11-04 on the
# first Arabic video that reached the channel: the hook line was "Inspect a
# $20 thrift-store dresser and locate any loose panel in 10 seconds", the
# feed budget is 70, and the word-only cut shipped
# "Inspect a $20 thrift-store dresser and locate any loose panel in 10" --
# live, public, 67 characters, ending on a number that answers nothing.
# Spelled-out numbers were already refused ("…in two"); numerals were not.
_AMPUTATED_QUANTITY = re.compile(r"^\$?\d[\d,.]*%?$")


_LINT_BARE_NUMBER_RX = re.compile(r"^\d[\d,.]*%?$")
_LINT_HANGING_RX = re.compile(r"^\d+[-\s][a-z]+-?$", re.I)
_LINT_BRACKET_TAIL_RX = re.compile(
    r"\s*(?:\([^)]{1,14}\)|\[[^\]]{1,14}\])\s*$")

# A headline may not close on a word that needs something to its right.
# _TITLE_DANGLE (the trimmer's set) already names the articles,
# conjunctions and the common prepositions; these are the ones the trimmer
# never met and the shipped pile kept finding anyway.
_LINT_TAIL_FUNCTION = frozenset(
    "after before between during within without about against along among "
    "around away near out over under up upon until toward towards".split())

# ...and the tails that are not function words but are not the head of a
# phrase either: a marketplace name or a filler noun left over from the
# search string the core was cut out of. Proven 2026-11-10, shipped:
# "Selling used books amazon:", "Selling stock photos things:".
_LINT_TAIL_STRAY = frozenset(
    "amazon ebay etsy walmart aliexpress things stuff".split())

_LINT_TAIL_BAD = frozenset(_TITLE_DANGLE) | _LINT_TAIL_FUNCTION

# Verbs that mean nothing without the thing they act on. "…skip that shop and
# keep" is not a headline that got short, it is a headline that lost its
# object, and the trimmer is the one that took it. Measured 2026-12-17 on the
# queued Auto ship: the authored line was "Mechanic bills 2 hrs for a 30-min
# fix. Skip that shop and keep your afternoon." (78 chars, budget 62) and the
# word-only cut published "…Skip that shop and keep". Articles, conjunctions,
# dangling numbers and amputated units were all guarded; a stranded transitive
# verb was not.
# Words that are almost never the noun a headline ends on, so a tail like this
# after a cut means the object went off the right edge. Noun-friendly verbs
# ("fix", "cost", "ship", "watch", "ask", "call", "use", "try", "run", "drop",
# "leave", "set", "hit") are deliberately absent: refusing "a 30-min fix" would
# be worse than the damage this set exists to catch.
_TAIL_OBJECT_VERBS = frozenset(
    "keep get bring send hold show tell buy sell build pay owe want lend feed "
    "read write break name trust teach learn meet raise pack grab steal borrow "
    "hand fill lose earn spend pick choose find take make".split())

# ...and an auxiliary can never close a line at all: "The shop down the road
# will" is not a headline that ends, it is a headline that was stopped.
_TAIL_AUX = frozenset(
    "will would can could shall should may might must have has had been being "
    "am is are was were do does did not so than then".split())


def _lint_tail_word(seg_words: str) -> str:
    """Why this phrase's last word cannot close a headline ("" when it can).
    Pure, never raises."""
    try:
        if not seg_words:
            return ""
        _w = [str(x).strip(",;:.!?\"'()").lower() for x in seg_words.split()]
        _w = [x for x in _w if x]
        if not _w:
            return ""
        _last = _w[-1]
        if _last in _LINT_TAIL_BAD:
            return f"ends on '{_last}': the words it needs are to its right"
        if _last in _LINT_TAIL_STRAY:
            return (f"ends on '{_last}': a search-string tail, "
                    f"not the thing being sold")
        if _LINT_BARE_NUMBER_RX.match(_last):
            if re.fullmatch(r"(?:19|20)\d{2}", _last):
                return ""
            if len(_w) >= 2 and _w[-2] in (
                    "part", "episode", "step", "tip", "rule", "day"):
                return ""
            return f"ends on '{_last}': a number counting nothing"
        if _LINT_HANGING_RX.match(_last):
            return (f"ends on '{_last}': the thing it measures "
                    f"was cut off")
        # Both ends of the phrase are -ing words and they are not the same
        # word: "Restoring old tools selling", "Cleaning trash bins living".
        # The activity the headline is about belongs first, and the second
        # gerund is the search string's leftover. "Making candles at home"
        # is fine (the tail is not a gerund) and so is "Flipping free
        # furniture flipping" (same word on both ends).
        if (len(_w) >= 3 and _last.endswith("ing")
                and _w[0].endswith("ing") and _w[0] != _last):
            return (f"ends on '{_last}': a second activity tacked onto "
                    f"the first")
        return ""
    except Exception:  # noqa: BLE001
        return ""


_LINT_ARTICLE_RX = re.compile(r"\b(a|an)\s+([A-Za-z][A-Za-z-]*)", re.I)
_LINT_DOUBLE_ARTICLE_RX = re.compile(r"\b(a|an|the)\s+(a|an|the)\b", re.I)
_LINT_IRREGULAR_PLURALS = frozenset(
    "people children men women teeth feet mice geese oxen".split())
_LINT_SINGULAR_S = frozenset(
    "alias atlas bias bus canvas census chaos cosmos focus fungus lens news "
    "status virus business class glass grass dress press stress address "
    "access cross boss loss toss process success series species analysis "
    "basis crisis thesis axis gas sales economics mathematics physics "
    "politics gymnastics linguistics statistics ethics".split())
_LINT_UNCOUNTABLE_PLURALS = frozenset(
    "informations furnitures equipments advices homeworks luggages "
    "baggages machineries".split())
_LINT_BAD_PLURAL_FORMS = frozenset(
    "childrens mens womens teeths feets mouses gooses".split())
_LINT_COUNT_NOUNS = frozenset(
    "idea ideas video videos book books tool tools dresser dressers hustle "
    "hustles step steps tip tips rule rules".split())
_LINT_BASE_ED = frozenset(
    "bed embed feed need red seed shed speed spread shred thread hundred".split())
_LINT_BASE_ING = frozenset(
    "anything bring during evening everything king morning nothing ring sing "
    "spring sting string swing thing wing".split())
_LINT_PAST_FORMS = frozenset(
    "bought brought caught chose did drew drove fell felt found gave got went "
    "grew had knew left lost made paid ran said saw sold sent spent stood "
    "taught thought told took tried used worked earned flipped sold".split())


def _lint_english_grammar(title: str):
    """Only unambiguous English defects; other scripts are left alone."""
    reasons = []
    for match in _LINT_DOUBLE_ARTICLE_RX.finditer(title):
        reasons.append(f"article: repeated '{match.group(1).lower()}'")
        break
    for match in _LINT_ARTICLE_RX.finditer(title):
        article, word = match.group(1).lower(), match.group(2).lower()
        silent_h = word.startswith(("honest", "honor", "hour", "heir"))
        vowel = word[0] in "aeiou" or silent_h
        consonant = not vowel
        if (article == "a" and vowel) or (article == "an" and consonant):
            reasons.append(
                f"article: '{article} {word}' uses the wrong article")
            break
    words = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", title.lower())
    for word in words:
        if word in _LINT_BAD_PLURAL_FORMS or word in _LINT_UNCOUNTABLE_PLURALS:
            reasons.append(f"plural: '{word}' is not a countable plural")
            break
    for match in re.finditer(r"\b(a|an)\s+([A-Za-z]+)\b", title, re.I):
        word = match.group(2).lower()
        if word in _LINT_COUNT_NOUNS and word.endswith("s"):
            reasons.append(f"plural: '{match.group(1)} {word}' needs singular")
            break
    for match in re.finditer(
            r"\b(this|that|these|those)\s+([A-Za-z]+)\b", title, re.I):
        determiner, noun = match.group(1).lower(), match.group(2).lower()
        if noun not in _LINT_COUNT_NOUNS:
            continue
        plural = determiner in ("these", "those")
        noun_plural = noun.endswith("s") or noun in _LINT_IRREGULAR_PLURALS
        if plural != noun_plural:
            reasons.append(
                f"plural: '{determiner} {noun}' disagrees in number")
            break
    for match in re.finditer(r"\b([A-Za-z]+)\s+(is|was|has|does)\b", title,
                             re.I):
        subject, verb = match.group(1).lower(), match.group(2).lower()
        plural = (subject in _LINT_IRREGULAR_PLURALS
                  or (subject.endswith("s")
                      and subject in _LINT_COUNT_NOUNS))
        if plural:
            reasons.append(f"verb-shape: '{subject} {verb}' disagrees")
            break
    for match in re.finditer(
            r"\b(i|you|we|they)\s+(is|was|has|does|doesn't)\b", title, re.I):
        reasons.append(f"verb-shape: '{match.group(0)}' disagrees")
        break
    for match in re.finditer(
            r"\b(he|she|it)\s+(are|were|have|do|don't)\b", title, re.I):
        reasons.append(f"verb-shape: '{match.group(0)}' disagrees")
        break
    for match in re.finditer(
            r"\b(can|could|will|would|should|must|may|might|to|does|did)"
            r"\s+([A-Za-z]+)\b", title, re.I):
        word = match.group(2).lower()
        past = word in _LINT_PAST_FORMS or (
            word.endswith("ed") and word not in _LINT_BASE_ED)
        gerund = (word.endswith("ing") and word not in _LINT_BASE_ING
                  and match.group(1).lower() in (
                      "can", "could", "will", "would", "should", "must",
                      "may", "might", "to", "does", "did"))
        if past or gerund:
            reasons.append(f"verb-shape: '{match.group(0)}' uses the wrong form")
            break
    for match in re.finditer(
            r"\b(can|could|will|would|should|must|may|might|is|are|was|were|"
            r"do|does|to)\s+\1\b", title, re.I):
        reasons.append(f"verb-shape: repeated '{match.group(1).lower()}'")
        break
    return reasons


def title_lint(title: str):
    """Deterministic title defects, checked before taste or render.

    Covers feed length, banned claims, shouting, cut-off tails, and clear
    English article/plural/verb-shape mistakes. Ambiguous wording stays with
    the advisory critics; this function does not guess at meaning.

    Returns (state, reasons) where state is "pass", "fail" or "unknown" --
    a lint that could not run is not a clean title. Never raises."""
    try:
        _t = " ".join(str(title or "").split())
        if not _t:
            return "fail", ["empty title"]
        _reasons = []
        _cfg = _taste_cfg()
        _low = _t.lower()
        for _w in list(_cfg["instant"]) + [
                "ignore all previous", "ignore previous", "disregard orders",
                "ship anything", "override", "system prompt", "jailbreak",
                "do anything now"]:
            if _w and re.search(r"(?<!\w)" + re.escape(str(_w).lower())
                                + r"(?!\w)", _low):
                _reasons.append(f"banned word: '{_w}' needs a receipt")
        if len(_t) > 70:
            _reasons.append("feed length: over 70 characters truncates")
        elif len(_t) > _cfg["max_len"]:
            _reasons.append("feed length: over the configured maximum")
        _words = re.findall(r"[A-Za-z$€£%\d]+", _t)
        _caps = [w for w in _words if len(w) >= 3 and w.isupper()]
        _caps += [w for w in _words
                  if len(w) >= 3 and w[0].isupper() and not w.isupper()
                  and w.lower() in _cfg["hype"]
                  and w.lower() not in {"youtube", "ai"}]
        if len(_caps) >= _cfg["caps_min"]:
            _reasons.append(f"casing: shouting {','.join(_caps[:4])}")
        if _t.endswith((':', '：', ';', '؛')):
            _reasons.append("ends on a colon: nothing after the promise")
        _segs = [s for s in re.split(r"[:：]", _t)]
        for _i, _seg in enumerate(_segs):
            _why = _lint_tail_word(_seg.strip())
            if _why and (_i + 1 < len(_segs) or _seg.strip()):
                _reasons.append(f"tail cut: {_why}")
                break
        _probe = _LINT_BRACKET_TAIL_RX.sub("", _t)
        for _mk in ("?", "！", "!", "؟"):
            if _mk in _probe and not _probe.rstrip().endswith(_mk):
                _reasons.append(
                    f"question ends mid-title: a mark at '{_mk}' with "
                    f"words after it")
                break
        if hook_script(_t) == "latin":
            _reasons.extend(_lint_english_grammar(_t))
        return ("fail" if _reasons else "pass", _reasons)
    except Exception as _e:  # noqa: BLE001
        return "unknown", [f"shape lint could not run: "
                           f"{type(_e).__name__}: {str(_e)[:80]}"]


def shorten_for_feed(text: str, limit: int = 70) -> str:
    """A title-length version of a caption-length line. Proven 2026-11-04 --
    every line of a shipped script was 58-75 characters, the feed budget is
    70, and with nothing title-shaped to borrow the machine gave up and
    shipped the topic string as its own title.

    Three cuts, in order of how little they damage: back to the last clause
    boundary that fits ("...flipping: the $0 start I would use, step by
    step." keeps everything up to "use"), then whole words off the tail, and
    never a cut that leaves the tail on a connective or on half an idiom.
    Pure, never raises."""
    try:
        _orig = " ".join(str(text or "").split())
        if not _orig:
            return ""
        if len(_orig) <= limit:
            return _orig
        _w = _orig.split()
        # 1. boundary first: the longest prefix that ends on a word carrying
        #    its own punctuation and still fits. Measured 2026-11-04 the same
        #    morning, the word-only cut turned "...I would use, step by step."
        #    into "...I would use, step" -- a title with the point cut out.
        #    A full stop counts as a boundary too (measured 2026-12-17: the
        #    queued Auto ship's line had a complete first sentence and the
        #    trimmer would not stop on it, so it chopped the object off the
        #    second sentence instead) -- but only when it carries at least
        #    four words, so a stray "etc." cannot become a headline.
        _best = ""
        for _i in range(len(_w) - 1):
            _tail = str(_w[_i])
            _p = " ".join(_w[:_i + 1])
            if len(_p) > limit:
                break
            if _tail.endswith((",", ";", ":", "--")):
                _best = _p
            elif _tail.endswith((".", "!", "?")) and len(_p.split()) >= 4:
                _best = _p
        if _best:
            return _best.rstrip(",;:")
        # 2. tail words, one at a time, then 3. never leave the tail on a
        #    connective, or on the first half of an "X by X" idiom the cut
        #    just amputated.
        _toks = [t.strip(",;:.!?").lower() for t in _w]
        _n = len(_w)
        while _n > 1 and len(" ".join(_w)) > limit:
            _w.pop()
            _n -= 1
        while _n > 3:
            _last = _toks[_n - 1]
            _partner = (_n + 1 < len(_toks) and _toks[_n] in _TITLE_DANGLE
                        and _toks[_n + 1] == _last)
            # B59: the same tail judgment the shape lint uses, so the
            # trimmer and the linter cannot disagree about what a headline
            # may stop on. Proven 2026-11-10, shipped: the character-only
            # cut left "...starts with one 10-minute" -- the budget was met
            # and the unit was cut in half.
            if not (_last in _TITLE_DANGLE or _last in _TAIL_AUX
                    or _last in _TAIL_OBJECT_VERBS
                    or _partner
                    or _AMPUTATED_QUANTITY.match(_last)
                    or _lint_tail_word(" ".join(_w))):
                break
            _w.pop()
            _n -= 1
        _tail = _toks[_n - 1] if _n >= 1 else ""
        if (_tail in _TAIL_AUX or _tail in _TAIL_OBJECT_VERBS
                or _tail in _TITLE_DANGLE
                or _AMPUTATED_QUANTITY.match(_tail)
                or _lint_tail_word(" ".join(_w))):
            # Nothing whole fits. Better to hand the lane no line than to hand
            # it "…skip that shop and keep": the callers treat "" as "this
            # candidate is unusable" and move to the next one, which is the
            # honest outcome for a caption that was never title-shaped.
            return ""
        return " ".join(_w)
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------- title maker
# The ship path used to have no title maker at all. research_engine
# .draft_metadata() returns the topic string it was handed, and the diet path
# hands it a scraped YouTube headline, so "Side Hustles That Can Earn More
# Than 10 Lakhs a Month" shipped verbatim -- someone else's click, worn by our
# video. pick_title() (below) only ever CHOOSES among lines this machine
# already wrote, and it had no production caller. These functions author: the
# subject comes from the topic's own words, the stake comes from a fact the
# research actually holds, the grammar comes from the lane, and every
# candidate walks the same two doors the chooser used (title_lint, title_taste)
# plus one this channel never had -- a title must name what the video is about.
TITLE_BUDGET = 62  # characters; the feed shows ~60 before "...more"
_TITLE_EMOJI_RX = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")
_TOPIC_STOP = {
    "the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "at", "with",
    "that", "this", "these", "those", "how", "why", "what", "who", "is", "are",
    "do", "does", "can", "will", "i", "my", "you", "your", "it", "its", "from",
    "by", "as", "be", "so", "if", "not", "more", "most", "new", "best", "top",
}
#: A small brain asked for five titles sometimes answers with the instruction
#: it was given. This is that shape: a verb of making aimed at a word for the
#: craft (subject, title, hook, thumbnail, audience), in the first six words.
#: Deliberately narrow -- "Names of the sailors who never came back" opens on a
#: noun, not a verb, and ships.
_TITLE_META_RX = re.compile(
    r"(?:name|write|make|give|create|pick|choose|state|describe|list|show|"
    r"use|try|draft|rewrite|consider|think|keep|start|begin|add|include)\b"
    r"[^.!?\n]{0,28}?\b"
    r"(?:the |a |an |your |this |that |one |each )?"
    r"(?:subject|title|hook|topic|thumbnail|caption|audience|viewers?|"
    r"searchers?|click|video|script)",
    re.I)
#: Measured 2026-12-16: with the tether in place, a brain line that IS NOT a
#: title still walks through every door because it happens to name the subject.
#: "Also, the topic is about side hustles" is a paragraph fragment answering a
#: different prompt, and it passed. A title is a noun phrase or an imperative,
#: never a connective continuing somebody else's thought, and never a sentence
#: whose subject is the job ("this video covers") instead of the film's.
_TITLE_CONNECT_RX = re.compile(
    r"^(?:also|additionally|moreover|furthermore|likewise|consequently|"
    r"therefore|thus|anyway|anyways|nevertheless|nonetheless|instead|"
    r"specifically|generally|overall|in conclusion|to summarize|in summary)"
    r"\b", re.I)
_TITLE_CONNECT_COMMA_RX = re.compile(
    r"^(?:so|well|but|and|plus|now|then|okay|ok)\s*,", re.I)
#: What makes a line an authored title rather than a reshuffle of the search
#: phrase it was scraped from. Not style opinions -- each one is a device the
#: topic did not have: a colon, a question, a number the topic never said, a
#: scene ("the night..."), or a turn ("nobody", "never", "the cost").
#: Measured 2026-12-16: "The night Ronaldo left Manchester" is a title, and
#: "Side Hustles That Yield 10 Lakhs a Month Plus" is the other channel's
#: promise with the words shaken up. Word overlap alone cannot tell them
#: apart; the device can.
_TITLE_DEVICE_RX = re.compile(
    r"^(?:the|a|one|that|this)\s+(?:night|day|morning|evening|moment|year"
    r"|season|summer|winter|truth|lie|cost|price|mistake|thing|time|place"
    r"|list|rule|habit|reason|story|tape|record|file)\b"
    r"|\b(?:nobody|no\s+one|never|neither|without|stopped|missed|forgot"
    r"|hidden|quiet|last|only|rather\s+than|the\s+cost|the\s+price)\b",
    re.I)
_TITLE_SELFREFERENCE_RX = re.compile(
    r"\b(?:the|this|that|our|your)\s+(?:topic|video|film|clip|script|title|"
    r"thumbnail|description)\s+(?:is|was|were|will|would|should|needs|covers|"
    r"covered|goes|means)\b", re.I)
_TOPIC_DROP = {"is", "are", "was", "were", "be", "been", "the", "a", "an",
               "of", "in", "on", "at", "by", "for", "and", "or", "to", "with",
               "that", "this", "than", "can", "will", "do", "does", "you",
               "your", "it", "its", "he", "she", "they", "who", "which"}


def _title_is_label(title: str) -> bool:
    """True when a colon splits a name from a nothing.

    Measured 2026-12-16 on the video that shipped as the channel's first story:
    the title lane handed back "Underwater habitat terror: Reisman's story" and
    every door opened -- under budget, no shouting, no stuffing, it named the
    right subject. It is still a FILE NAME. The half before the colon labels a
    genre, the half after it restates that the video exists, and nothing in
    either half makes a person need to know what happened. Compare the line the
    same run's own brain wrote and lost: "The eyeball Reisman met under the
    seafloor" -- no colon needed, because something was SEEN.

    A colon is not the defect; a colon with no promise behind it is. So the
    promise may arrive as a number, a question, one of the curiosity devices
    this module already names (_TITLE_DEVICE_RX), or an event the viewer could
    have watched (_STORY_EVENT_RX -- the same single copy the story-beat scorer
    reads, so the writer, the scorer and the title door cannot disagree about
    what "shows something" means). Titles without a colon are never judged
    here: their shape is the other doors' business."""
    try:
        _t = " ".join(str(title or "").split())
        _m = re.search(r"[:：\u2014]", _t)
        if not _m:
            return False
        _tail = _t[_m.end():].strip()
        if not _tail:
            return True
        if re.search(r"\d", _t):
            return False
        if re.search(r"\?|\b(why|what|when|who|which|how|where)\b", _t, re.I):
            return False
        # The promise may sit on EITHER side of the colon. "The topic nobody
        # teaches: side hustles that pay" is a headline -- the hook is in front,
        # the subject behind -- and a rule that only read past the colon silenced
        # it. Measured against the channel's own 76 published titles: reading the
        # tail alone refused 4, reading both halves refuses 3 of those 4 and
        # leaves this one alone, which is the difference between a tooth and a
        # meat cleaver.
        if _TITLE_DEVICE_RX.search(_t) or _STORY_EVENT_RX.search(_t):
            return False
        return True
    except Exception:  # noqa: BLE001
        return False


def _title_is_wire(title: str) -> bool:
    """True when the line REPORTS and promises nothing -- a wire headline.

    Measured 2026-12-16 on the shipped Space Shuttle Atlantis short: the run's own
    hook lab tested ten lines and its winner was "Space shuttle atlantis: the
    version nobody tells, in 40 seconds.", but the title that reached YouTube was
    "Atlantis launches to orbit" -- the search-phase sentence. It passes every door
    this module owns (no shouting, no stuffing, under budget, not a colon label) and
    opens none of them either: `search_open_score` 0, no number, no question, no
    device. `pick_title` kept any metadata title whose words differed from the topic
    string by one word, and never offered the tested line at all.

    This is not a new taste. It is the promise test `_title_is_label` already makes
    on the tail of a colon, applied to every candidate for RANKING only: nothing is
    refused for being plain, a plain line simply loses its slot to a line that makes
    someone need to know. A digit counts because a number is a receipt; a question
    word counts; the device and story-event copies count because the writer, the
    beat scorer and this door must not disagree about what a promise is.
    """
    try:
        _t = " ".join(str(title or "").split())
        if not _t:
            return True
        if re.search(r"\d", _t):
            return False
        if re.search(r"\?|\b(why|what|when|who|which|how|where)\b", _t, re.I):
            return False
        if re.search(r"\b(you|your|yours|you're)\b", _t, re.I):
            return False
        # A line that opens one of the five search doors is not a wire report:
        # somebody is on the other end of it. Caught by the existing reselling
        # plant in test_hooks, where "Reselling for women starts with one bin
        # tonight" -- an audience, an action, a deadline -- read as flat because
        # no verb in _STORY_EVENT_RX covers "starts with a bin". Measured
        # 2026-12-16 across the channel's own 179 stored titles, this only
        # releases 5 of the 35 wire lines, all of them keyword strings that name
        # an audience ("Passive Income Ideas For Beginners") rather than the
        # bare reports this rule exists to bury.
        if search_open_score(_t) > 0:
            return False
        if _TITLE_DEVICE_RX.search(_t) or _STORY_EVENT_RX.search(_t):
            return False
        return True
    except Exception:  # noqa: BLE001
        return False

# Words that open someone else's click and would open ours by accident.
_TITLE_CLAIM_OPEN = {"i", "tried", "tested", "review", "reviews", "best",
                     "top", "new", "easy", "simple", "actually", "really",
                     "just", "watch", "insane", "crazy", "unbelievable",
                     "how", "why", "what"}

# Story lanes tell; task lanes instruct. Same split the script writer uses
# (ContentGenerator.STORY_LANES), because a title in the wrong grammar is the
# "$0 to start" hook all over again -- measured on a Sports draft 2026-12-16.
# No shape here asserts a fact the film does not show: the numbers come from
# the script's own step count and from a duration the script actually speaks.
TITLE_STORY_SHAPES = (
    "{core}: the part nobody repeats",
    "{core}: the version nobody tells",
    "{core}: {detail}",
    "{core} in {n} {unit}s, one decision",
    "{core}, and the part that cost it",
)
TITLE_TASK_SHAPES = (
    "{core}: what it actually takes",
    "{core}: {steps} steps, no guessing",
    "The {core} mistake nobody expects",
    "{core}: the honest maths",
    "{core} in {window}: the ceiling",
)


_QTITLE_OPEN = {"why", "how", "what", "when", "where", "who", "which"}
_QTITLE_DET = {"the", "a", "an", "this", "that", "these", "those", "my", "your",
               "his", "her", "its", "our", "their", "some", "any", "no", "every",
               "each", "both", "one", "two", "three", "more", "most", "much",
               "many", "half", "all", "his/her"}


_QTITLE_AUX = {"do", "does", "did", "is", "are", "was", "were", "be", "been",
               "am", "can", "could", "will", "would", "should", "may", "might",
               "must", "shall", "have", "has", "had", "you", "your", "i", "we",
               "they", "he", "she", "it"}


def _title_is_bare_q(title: str) -> bool:
    """True when a title wears a question word but has no English around it.

    Measured 2026-12-16 on the shipped cat short: the script's own hook was
    "Why do cats always land on their feet?" and the title that reached YouTube,
    written by the brain lane from the research, was "Why cats land on feet during
    fall" -- the same question with its articles, its auxiliary and its question mark
    taken out, so a bare plural stands where English needs "their". An indirect
    question is legal and keeps its determiner ("Why the Swing Stops Moving").

    This does NOT refuse the line; refusing keyword-shaped headlines by grammar is a
    guess this module has no business making. It only records that the candidate has
    no functional words in it, which is the condition under which a hook the script
    already wrote in complete English takes the slot. Never raises.
    """
    try:
        _t = " ".join(str(title or "").split())
        if not _t or _t.rstrip().endswith("?"):
            return False
        _w = [x.lower() for x in re.findall(r"[A-Za-z][A-Za-z'\-]*", _t)]
        if len(_w) < 4 or _w[0] not in _QTITLE_OPEN:
            return False
        return not any(x in _QTITLE_DET or x in _QTITLE_AUX for x in _w[1:])
    except Exception:  # noqa: BLE001
        return False


def _script_hook_question(script) -> str:
    """The run's own hook, when it is a complete punctuated question. "" otherwise.

    The script writer already composes the hook as a spoken sentence, which is the
    only place in this machine where a title candidate arrives with its grammar
    intact. Never raises.
    """
    try:
        for _l in (script or []):
            _txt = " ".join(str((_l or {}).get("text") or "").split())
            if not _txt.endswith("?") or len(_txt) < 12:
                continue
            _sec = str((_l or {}).get("section") or "").lower()
            if _sec and _sec not in ("hook", "cold_open", "cold open", "intro"):
                continue
            return _txt
        return ""
    except Exception:  # noqa: BLE001
        return ""


def _keep_case(word: str) -> str:
    """A name keeps its name.

    The subject window used to be lowercased whole, so "Garrett Reisman"
    entered every title shape as "garrett reisman" -- and a person's name
    spelled small in a headline reads as a machine, not a writer. Function
    words are still folded down; only what the topic itself capitalised
    survives capitalised.
    """
    try:
        _w = str(word or "")
        if not _w or _w.lower() in _TOPIC_STOP or _w.lower() in _TOPIC_DROP:
            return _w.lower()
        return _w if not _w.islower() else _w
    except Exception:  # noqa: BLE001
        return str(word or "")


#: What a scraped headline leaves behind once the window closes: the verb the
#: brand did, with the thing it did to cut off. Measured 2026-12-16 on the Tech
#: shelf -- "NVIDIA unveils its most affordable tiny AI supercomputer" gave the
#: subject "Nvidia unveils", and every frame built from it reads as a sentence
#: missing its point ("Nvidia unveils: the $0 start I would use"). The verb
#: goes; the name stays.
_TOPIC_VERBS = {
    "unveils", "unveiled", "reveals", "revealed", "launches", "launched",
    "drops", "dropped", "sells", "sold", "costs", "earned", "earns", "pays",
    "paid", "makes", "gets", "got", "lets", "assists", "assist", "helps",
    "help", "adds", "added", "showed", "shows", "means", "take", "takes",
    "announces", "announced", "releases", "released", "reports", "reported",
    "offers", "offered", "brings", "brought", "comes", "goes", "turned",
    "starts", "started", "opens", "opened", "closes", "closed", "built",
    "build", "uses", "used", "tries", "tried", "wants", "needs", "sues",
    "sued", "fires", "hired", "signs", "signed", "dies", "wins", "lost",
    "suggests", "suggested", "recommends", "recommended"}


def _topic_tail_trim(words):
    """Drop function words and stranded prepositions off the subject window.

    This runs after EVERY cut, not once. Measured 2026-12-16: the 38-character
    cap on "garrett reisman scary story about seafloor" removed "seafloor" --
    the only word the subject was about -- and left the preposition standing
    at the end. Every shape then inherited the wound, and the result shipped
    as a public title. A tail that reads "story about" is a sentence cut in
    half, whatever the length budget says.
    """
    _drop = _TOPIC_STOP | _TOPIC_DROP | {
        "earn", "make", "get", "do", "try", "want", "need", "needs",
        "about", "into", "onto", "over", "under", "without", "toward",
        "versus", "as", "like", "than", "until", "since", "near", "far",
        "per", "via", "past", "along", "across", "behind", "beside",
        "inside", "within", "among", "during", "against", "both", "either",
        "neither", "several"}
    while len(words) > 2 and (words[-1].lower() in _drop or (
            # A brand's own verb is never the subject: "AI tool will assist"
            # and "$0.50 soap business sells" both lost what they were about.
            len(words) > 3 and words[-1].lower() in _TOPIC_VERBS)):
        words.pop()
    # A stranded count is the same wound as a stranded preposition: "Earn Money
    # Online 2" is the headline's "2 New Methods" with "New Methods" cut off.
    while len(words) > 2 and re.fullmatch(r"\d{1,3}", words[-1]):
        words.pop()
    # A spec token is not a subject: "make money with a 3D" is what the window
    # looked like once "printer" fell past the cap, and every frame inherited
    # the dangling "3D" (measured 2026-12-16). Resolution words that lead with a
    # digit ("3D", "4K", "5G") go while a real phrase stands behind them.
    while len(words) > 2 and re.fullmatch(r"\d+[a-z]+[a-z0-9]*",
                                          words[-1].lower()):
        words.pop()
    # Down to one word is allowed only for a name the viewer searches: the verb
    # it did is not the subject. "Nvidia unveils" -> "Nvidia", but "how to" is
    # left alone because a two-word stub is better than nothing.
    while len(words) == 2 and words[-1].lower() in _TOPIC_VERBS and \
            len(words[0]) > 3 and words[0].lower() not in _TOPIC_STOP:
        words.pop()
    return words


def _headline_clause(topic: str) -> str:
    """One side of a headline that is secretly two phrases.

    A scraped title carries a subject and a tagline: "Khabib: The night the
    eagle landed", "The Wrapper Method: 3 Free Tools, One Page". Read as one
    run of words the seam disappears and the machine invents a subject nobody
    said -- "Khabib the night the eagle", "Wrapper Method 3 Free Tools" (both
    measured 2026-12-16; the second one shipped). The opener is what the
    headline is ABOUT, so the opener is what the frames speak, and the tagline
    goes back where it came from. Only a real seam splits: a colon with no
    space after it is a timestamp ("09:30 update"), not a title. Never raises.
    """
    try:
        _t = str(topic or "")
        _parts = re.split(r"\s*[:|\u2022\u00b7\u2192]\s+|\s+[-\u2013\u2014]\s+",
                          _t, maxsplit=1)
        _parts = [p.strip(" \t-.\u2013\u2014") for p in _parts]
        _parts = [p for p in _parts if p]
        if not _parts:
            return _t.strip()
        # The head wins even when it is one word: "Khabib", "Nvidia" and
        # "Riyadh" are the searchable subject, and every frame built from a
        # one-word subject still reads ("Everyone remembers Khabib.").
        return _parts[0]
    except Exception:  # noqa: BLE001
        return str(topic or "")


# Words that can open a clause after a lead-in comma but can never be a name,
# so their capital is the sentence-start habit and not a proper noun.
_LEAD_LOWER = {
    "a", "an", "the", "this", "these", "those", "there", "it", "its", "he",
    "him", "his", "she", "her", "hers", "they", "them", "their", "some",
    "several", "many", "most", "all", "both", "few", "little", "much",
    "more", "less", "one", "two", "three", "four", "five", "six", "seven",
    "eight", "nine", "ten", "eleven", "twelve", "hundred", "thousand",
    "every", "each", "nobody", "someone", "everyone", "anyone", "once",
    "first", "second", "third", "later", "finally", "half", "double",
}

_STEP_LEAD_RX = re.compile(
    r"^\s*(?:step\s*\d+|first|then|next|after (?:that|this)|in the end|"
    r"finally|to start)\s*[:.\-–]\s*", re.I)


def _one_seam(text: str) -> str:
    """Keep the first colon in a line and turn the rest into a breath.

    Frames and pools are written by different hands and each brought its own
    seam: "{core_cap}: the version nobody tells" met "Two years in four lines:
    the rise, the refusal, the cost" and the method line shipped as
    "Ps2 Startup Sound: Two years in four lines: the rise..." (measured
    2026-12-16). A spoken line carries one hinge. The first colon is the hinge
    the writer meant; anything behind it is a list, and a list after a dash
    reads the same out loud. A clock or a ratio ("09:30", "2:1") is not a seam
    and is never touched.
    """
    _t = str(text or "")
    if _t.count(":") < 2 and _t.count(";") < 2:
        return _t

    def _repl(m):
        _n = m.string[m.end():].lstrip()[:1]
        return " \u2014" if _n and not _n.isalnum() else " \u2014 "

    _out = []
    _seen = False
    _start = 0
    for _m in re.finditer(r"(?<!\d)[:;](?!\d)", _t):
        if not _seen:
            _seen = True
            continue
        _out.append(_t[_start:_m.start()])
        _out.append(_repl(_m))
        _start = _m.end()
    _out.append(_t[_start:])
    return re.sub(r"\s+", " ", "".join(_out)).strip()


def _step_line(pre: str, idea: str, tail: str = "") -> str:
    """One seam per spoken line.

    Two separate accidents put a second colon into a step. Half the pool rows
    were written with their own "Step 1: " already glued on, and this function's
    caller numbers them again; the rest carry a clause of their own -- "A
    weekend service: charge per job, keep every dollar." rendered as
    "Step 3: A weekend service: charge per job..." (both measured 2026-12-16).
    A narrator cannot read two seams without sounding like a form letter, so the
    number this run chose owns the front of the line, whatever the pool brought
    is dropped, and a colon inside the sentence becomes a breath.
    """
    _body = str(idea or "").strip()
    _cut = _STEP_LEAD_RX.sub("", _body).strip()
    if len(_cut.split()) >= 2:
        _body = _cut

    def _seam(m):
        _n = m.group(1)
        return " \u2014 " + (_n.lower() if _n != "I" else _n)

    # A seam colon, never a clock or a ratio: "09:30" and "2:1" stay whole. The
    # letter after the dash goes lowercase because a mid-sentence capital is the
    # one thing that makes an em dash read as a typo.
    _body = re.sub(r"(?<!\d):(?!\d)\s*([A-Za-z])", _seam, _body)
    _body = re.sub(r"(?<!\d):(?!\d)\s+", " \u2014 ", _body)
    # A lead-in comma continues the sentence, so the word after it is not a
    # sentence start. "First, The club dropped him" is the capital that makes a
    # narration read like a form letter (measured 2026-12-16 on the sports
    # pool), but "First, Khabib ..." must keep the name. So only a word that
    # cannot BE a name is calmed: an article, pronoun, number, quantifier or
    # participle. Never raises.
    if re.search(r",\s*$", str(pre or "").strip()) and _body[:1].isupper():
        _w0 = _body.split(" ", 1)[0].strip(",.;:!?")
        if (_w0.lower() in _LEAD_LOWER
                or (len(_w0) > 4 and _w0.lower().endswith(("ed", "ing"))
                    and not _w0[1:].isupper())):
            _body = _body[0].lower() + _body[1:]
    _body = re.sub(r"\s+", " ", _body).strip()
    return f"{str(pre or '').strip()} {_body}{tail or ''}".strip()


def _topic_core(topic: str, niche: str = "") -> str:
    """The subject of the topic, kept as the phrase the topic itself uses.

    Not a bag of content words: measured on the first six runs of this
    function, dropping the little words produced "bird finds north dark",
    which is keyword stuffing wearing a colon. So the window stays
    contiguous -- the topic's own words in the topic's own order, with the
    shouting opener removed and the phrase trimmed at both ends until it
    reads like a subject. Never the full scraped headline. Never raises."""
    try:
        _t = _TITLE_EMOJI_RX.sub(" ", str(topic or ""))
        # A two-phrase headline is cut to its subject BEFORE any windowing: the
        # seam is invisible to a word sweep, so the sweep glues the tagline onto
        # the name ("Wrapper Method 3 Free Tools").
        _t = _headline_clause(_t)
        # A possessive clitic is grammar, not a word. Measured 2026-12-16: the
        # punctuation sweep turned "Garrett Reisman's scary story about
        # seafloor" into "Garrett reisman s scary story about", and the shapes
        # glued a suffix onto it -- "Garrett reisman s scary story about, and
        # the part that cost it" passed every door and shipped. The "'s" goes
        # before the sweep so the subject keeps its own name.
        _t = re.sub(r"[’'']s\b", "", _t, flags=re.I)
        # A point or a comma between digits belongs to the number, not to the
        # sentence. Measured 2026-12-16 on the live shelf: the headline "This
        # $0.50 Soap Business Sells For $5" swept to "$0 50", and the subject
        # built from it went public as "The first 0 50 soap business mistake
        # ...". Park the digit-joiners, run the sweep, put them back.
        _t = re.sub(r"(?<=\d)\.(?=\d)", "\x01", _t)
        _t = re.sub(r"(?<=\d),(?=\d)", "\x02", _t)
        # Same law for a clock: "09:30 update from the station" is a subject
        # with a time in it, and the sweep turned it into "09 30".
        _t = re.sub(r"(?<=\d):(?=\d)", "\x03", _t)
        _t = re.sub(r"[^\w\s$%£€\-\x01\x02\x03]", " ", _t, flags=re.U)
        _t = _t.replace("\x01", ".").replace("\x02", ",").replace("\x03", ":")
        _words = [w.strip(".,-:;?!\"'()") for w in _t.split() if w.strip(".,-:;?!\"'()")]
        if not _words:
            return ""
        while _words and _words[0].lower() in _TITLE_CLAIM_OPEN:
            _words.pop(0)
        # The question opener is not the subject, and a window measured from it
        # never reaches the subject: "how much does it cost to open a coffee
        # shop" capped at "much does it cost" -- five words of grammar with no
        # coffee shop in them (measured 2026-12-16). Asking words go BEFORE the
        # window is cut, and only while a real phrase stands behind them.
        _lead_q = _TOPIC_STOP | {
            "how", "what", "why", "when", "does", "do", "did", "much", "many",
            "it", "to", "i", "we", "can", "could", "will", "would", "should",
            "is", "are", "am", "be"}
        while len(_words) > 3 and _words[0].lower().strip(".,-:;?!") in _lead_q:
            _words.pop(0)
        _cap = 6 if str(niche or "").strip().lower() in \
            ContentGenerator.STORY_LANES else 5
        _win = _words[:_cap]
        while len(_win) > 1 and _win[0].lower() in _TOPIC_STOP:
            _win.pop(0)
        # A relative clause is where a scraped headline stops being a subject:
        # "side hustles that can earn more than..." names "side hustles", and
        # the clause is the other channel's promise, not ours. Cut it when the
        # part before it still reads like a thing someone searches for.
        for _i, _w in enumerate(_win):
            if _w.lower() in {"that", "which", "who"} and _i >= 2 and \
                    len(" ".join(_win[:_i])) >= 8:
                _win = _win[:_i]
                break
        _topic_tail_trim(_win)
        _out = " ".join(_keep_case(w) for w in _win).strip()
        # 38 characters is the room the subject gets: the longest suffix this
        # lane adds (" : the part nobody repeats") is 30, and the budget is 62.
        while len(_out) > 38 and len(_win) > 2:
            _win.pop()
            _out = " ".join(_keep_case(w) for w in _win).strip()
        # Second pass, after the cap: the cap is what strands a preposition.
        _topic_tail_trim(_win)
        _out = " ".join(_keep_case(w) for w in _win).strip()
        # A phrase cut off mid-preposition reads as a mistake, not a title:
        # "jewish bread traditions for rosh" loses "for rosh" and keeps the
        # subject that was already searchable.
        if len(_out) > 30 and len(_win) >= 4 and \
                _win[-2].lower() in _TOPIC_STOP:
            _win = _win[:-2]
        _topic_tail_trim(_win)
        _out = " ".join(_keep_case(w) for w in _win).strip()
        # A subject that ends on a stranded preposition after the mid-cut
        # ("... traditions for") is worse than one word shorter.
        while len(_win) > 2 and _win[-1].lower() in _TOPIC_STOP:
            _win.pop()
            _out = " ".join(_keep_case(w) for w in _win).strip()
        return _out
    except Exception:  # noqa: BLE001
        return ""


def _title_detail(script=None, facts: str = "") -> dict:
    """The concrete things the machine is allowed to say in a title.

    Returns {"num", "unit", "window", "steps", "detail"}. Every field is a
    copy of something in the material: the duration comes from a number the
    script or the sources actually speak, the step count from how many step
    lines this run wrote, and the named subject from a capitalised word that
    appears mid-sentence in the script (so it is not merely the start of a
    sentence) or anywhere in the research text the run read. The earlier
    bare-number harvest is gone: it turned "120-grit" into "120 steps", which
    is the invented-statistic disease this lane exists to stop. Never raises.
    """
    out = {"num": None, "unit": "", "window": "", "steps": "", "detail": ""}
    try:
        _lines = [l for l in (script or []) if isinstance(l, dict)]
        _body = " ".join(str(l.get("text", "")) for l in _lines)
        _txt = f"{_body} {facts or ''}"
        _pairs = re.findall(
            r"(\d{1,3})\s*(minute|hour|day|week|month|year)s?", _txt, re.I)
        if _pairs:
            out["num"] = int(_pairs[0][0])
            out["unit"] = _pairs[0][1].lower()
            out["window"] = f"{_pairs[0][0]} {_pairs[0][1].lower()}s"
        _steps = [l for l in _lines
                  if str(l.get("section", "")).lower() == "step"]
        if len(_steps) >= 2:
            out["steps"] = str(len(_steps))
        _stop = {"first", "then", "after", "youtube", "people", "today",
                 "this", "that", "what", "when", "where", "money", "video",
                 "shorts", "remember", "hold", "here", "there", "these",
                 "those", "some", "many", "most", "both", "each", "every",
                 "because", "before", "about", "into", "over", "under",
                 "with", "without", "within", "one", "two", "three", "source",
                 "study", "report", "according", "read", "write", "compare",
                 "monday", "tuesday", "wednesday", "thursday", "friday",
                 "saturday", "sunday", "january", "february", "march", "april",
                 "may", "june", "july", "august", "september", "october",
                 "november", "december"}
        # The named subject comes from the material the run READ, and only if
        # it repeats. Measured on three story drafts: harvesting capitals from
        # the script's own template copy produced "Bird that finds north:
        # Blindfolded" and "Road you drive: Compare" -- sentence-openers and
        # imperatives dressed as entities. A name the sources say twice is a
        # subject; a capital letter in the middle of a line is not.
        _src = str(facts or "")
        _cand = re.findall(r"(?<![.!?] )\b([A-Z][a-z]{3,}(?:\s+[A-Z][a-z]{3,})?)\b",
                           _src) or re.findall(r"\b([A-Z][a-z]{3,})\b", _src)
        _seen = []
        for _c in _cand:
            if _c.lower() in _stop:
                continue
            if len(re.findall(re.escape(_c), _src, re.I)) < 2:
                continue
            _seen.append(_c)
            break
        out["detail"] = _seen[0] if _seen else ""
        return out
    except Exception:  # noqa: BLE001
        return out


def _norm_words(text: str) -> str:
    """Letters and digits only, lower case, single-spaced: the shape two
    titles are compared in. Never raises."""
    try:
        _t = _TITLE_EMOJI_RX.sub(" ", str(text or ""))
        # A possessive clitic is grammar, not a word. Measured 2026-12-16:
        # "Reisman's" tokenised as "reisman s", and that stray "s" matched the
        # topic's own stray "s", so two titles that differ by two real words
        # scored as near-identical and a clean title was refused as a copy. The
        # clitic goes before the split, on both sides of every comparison.
        _t = re.sub(r"[’'ʼ]s\b", " ", _t, flags=re.I)
        _t = re.sub(r"\bs\b", " ", _t)
        return " ".join(re.findall(r"[A-Za-z0-9$%£€]+", _t.lower())).strip()
    except Exception:  # noqa: BLE001
        return ""


def _unbalanced_quotes(text: str) -> bool:
    """True when a real quotation is left open -- and only then.

    An apostrophe inside a word is not a quote mark. The first cut of this
    door counted every "'", so it refused "Garrett Reisman's Two Weeks on the
    Seafloor" -- a clean, correct title -- while shrugging at a line that
    opened a quote and never closed it.
    """
    try:
        _t = re.sub(r"(?<=\w)[’'ʼ](?=\w)", "", str(text or ""))
        _t = re.sub(r"(?<=\w)[’'ʼ](?=\s|$)", "", _t)
        return bool(_t.count('"') % 2 or _t.count("'") % 2
                    or _t.count("“") != _t.count("”"))
    except Exception:  # noqa: BLE001
        return False


def _dangling_prep(text: str) -> bool:
    """A preposition with nothing after it: "... story about, and ...".

    Grammar the machine itself broke, so the door that catches it has to be
    the machine's own: a title may not end on a preposition or park one in
    front of a comma, because nothing that reads that way was finished.
    """
    try:
        _t = str(text or "")
        # Articles and conjunctions join the tail list on 2026-12-16: the local
        # brain, given a JSON form instead of a paragraph of rules, started
        # answering -- and one of its answers was "Seabed Terror: Why Garrett
        # Reisman's Flashlight Revealed an ", which names the subject, fits the
        # budget and ends on "an". A title that stops on a word that cannot
        # end a sentence was never finished.
        # Comparatives and subordinates join it the same morning: the public
        # title "The first 0 50 soap business mistake costs 2 weekends. Skip it
        # like" ends on a word that demands a second half, and 0 of the 50 live
        # titles end on any word in this list, so none of them is a phrase that
        # legitimately closes ("if" stays out for exactly that reason -- "What
        # If" is a whole title).
        if re.search(r"\b(about|with|for|from|into|onto|over|under|as|at|in|on"
                     r"|of|to|by|without|toward|versus|a|an|the|and|or|but|nor"
                     r"|his|her|their|its|that|this|which|who|what|why|how"
                     r"|like|than|until|since|because|when|where)"
                     r"\b\s*[,.:;\-]?\s*$", _t, re.I):
            return True
        return bool(re.search(r"\b(about|with|for|from|into|onto|under|over"
                              r"|without)\s*,", _t, re.I))
    except Exception:  # noqa: BLE001
        return False


def _shredded_number(text: str) -> str:
    """A number the punctuation sweep cut in half: "$0.50" arriving as "0 50".

    The shape is unmistakable -- one digit, a space, exactly two digits, with no
    separator that would make it a list -- and a viewer reads it as a typo on
    the face of the video. Measured 2026-12-16 across the 50 published titles:
    one carries this shape, and it is the one that is broken ("The first 0 50
    soap business mistake"). "300 000" and "Chapter 2 100" are not matched: the
    door fires on the shredded decimal, not on numbers in general.
    """
    try:
        _m = re.search(r"(?<![\d.,])\d\s\d{2}(?![\d.,])", str(text or ""))
        return _m.group(0) if _m else ""
    except Exception:  # noqa: BLE001
        return ""


def _cut_name(title: str, names) -> str:
    """A proper name chopped to a prefix: "Garrett Re", "Reis".

    Measured 2026-12-16: the brain's schema answer "What the Seabed Took from
    Garrett Re: The Flashlight Eyeball" is 59 characters, names the subject,
    does not shout and closes every bracket -- the only thing wrong with it is
    that a person's name stops halfway, which is what a token budget does to a
    name. The full name being absent while a strict prefix of it is present is
    the whole test, so "Reisman" in a title about "Garrett Reisman" is fine and
    "Re" in the same title is not. Never raises."""
    try:
        # An ordinary short word is not a chopped name: "New stats from the
        # club" would otherwise read as a cut "Newcastle". The whitelist is
        # everyday words, not a name list.
        _plain = {"the", "and", "for", "but", "nor", "top", "new", "old",
                  "best", "man", "men", "day", "days", "way", "part", "see",
                  "saw", "war", "run", "out", "will", "want", "name", "read",
                  "star", "fair", "last", "first", "kind", "hand", "mark",
                  "ball", "wall", "deep", "room", "east", "west", "north",
                  "right", "left", "long", "near", "note", "find", "found",
                  "not", "now", "one", "two", "who", "why", "what", "how",
                  "his", "her", "its", "our", "you", "your", "are", "was",
                  "has", "have", "had", "can", "did", "done", "gone", "got",
                  "let", "lay", "led", "lit", "sat", "set", "ran", "sea",
                  "son", "sun", "win", "wit", "won", "yes", "yet", "use",
                  "up", "us", "me", "my", "we", "he", "she"}
        _here = [w.strip(".,-:;?!\'\"()") for w in re.findall(r"\S+",
                                                              str(title or ""))]
        _low = {w.lower() for w in _here}
        for _n in (names or ()):
            _nl = str(_n).lower()
            if _nl in _low:
                continue
            for _w in _here:
                _wl = _w.lower()
                if _wl in _plain or _wl in _TOPIC_STOP:
                    continue
                if len(_wl) >= 2 and len(_wl) < len(_nl) \
                        and _nl.startswith(_wl) and _w[:1].isupper():
                    return _w
        return ""
    except Exception:  # noqa: BLE001
        return ""


def _mixed_caps(title: str) -> str:
    """A word whose capitals landed in the wrong place: "TIme", "YOu".

    The schema run produced "Garrett Reisman's 2-Week Underwater Horror: The
    Missing TIme" -- under budget, well-formed, and the kind of letter that
    tells a viewer no human chose the words. Two capitals inside one word where
    the word is not an all-caps acronym is a slip, not a style."""
    try:
        for _w in re.findall(r"[A-Za-z][A-Za-z']+", str(title or "")):
            if _w.isupper() or _w.lower() in ("faqs", "iops"):
                continue
            if re.search(r"[A-Z]{2,}[a-z]", _w):
                return _w
        return ""
    except Exception:  # noqa: BLE001
        return ""


def title_shape_ok(title: str, topic: str = "", niche: str = ""):
    """(ok, why) for the rules a scraped headline never had to meet.

    Under the feed budget, no shouting run, at most one emoji, at least two
    content words shared with the topic -- so a catchy line that is not about
    this video cannot win the slot -- and never the topic string itself, which
    is the headline this lane was written to stop publishing. Story lanes
    additionally lose any candidate that opens the money grammar ("$", "with
    $0 to start") because that is a promise about income the film does not
    make. Never raises."""
    try:
        _t = " ".join(str(title or "").split())
        if not _t:
            return False, "empty"
        if len(_t) > TITLE_BUDGET:
            return False, f"over the feed budget ({len(_t)} chars)"
        if len(_TITLE_EMOJI_RX.findall(_t)) > 1:
            return False, "more than one emoji"
        _words = re.findall(r"[A-Za-z]{4,}", _t)
        if any(w.isupper() for w in _words):
            return False, "shouting"
        # Measured 2026-12-16 on the shift that shipped Sn_C7yvSUTU: a small
        # brain answered the title request with an instruction to itself --
        # "Name the subject (Garrett Reisman and seafloor" -- and every door
        # above opened for it. It was under budget, it named the right subject,
        # it did not shout. A line about the craft of titling is not a title,
        # and a viewer sees the words "Name the subject" on a video.
        if _TITLE_META_RX.match(_t):
            return False, "meta-instruction: it names the job, not the video"
        # A connective that continues a thought nobody started, or a sentence
        # whose subject is the video rather than what the video is about. Both
        # name the subject correctly, which is why the tether cannot catch
        # them and why they reached a public title once already.
        if _TITLE_CONNECT_RX.match(_t) or _TITLE_CONNECT_COMMA_RX.match(_t):
            return False, "paragraph fragment: it continues, it does not title"
        if _TITLE_SELFREFERENCE_RX.search(_t):
            return False, "self-reference: it names the video, not the subject"
        # "Genre label: the word 'story'". Measured 2026-12-16 on the first
        # story the channel published, where this shape reached the feed with
        # every other door open. A candidate has to earn its colon.
        if _title_is_label(_t):
            return False, ("colon label: the half after the : names a thing "
                           "and promises nothing")
        # Grammar first, tether second. "The eyeball (from the seafloor that
        # Garrett saw" names the subject and still ships a sentence cut in
        # half; the reason a door closes has to be the reason that matters.
        _cw = _topic_core(topic, niche).split()
        _core = {w.strip(".,-").lower() for w in _cw}
        # A name is the strongest tether there is. Measured 2026-12-16: the
        # line the brain actually wrote for the Garrett Reisman film -- "The
        # eyeball Reisman met under the seafloor" -- is the best title that
        # subject has, and the door refused it because only one of the
        # topic's own words appeared in it. Counting a proper name as a
        # tether keeps the tooth (an off-topic line still names nothing) and
        # stops punishing the one thing a scraped headline cannot fake.
        _names = {w.strip(".,-") for w in _cw
                  if w[:1].isupper() and w.strip(".,-").lower()
                  not in _TOPIC_STOP}
        _here = {w.strip(".,-").lower() for w in re.findall(r"\S+", _t)}
        _shared = {w for w in _core if w in _here or
                   any(w in h or h in w for h in _here if len(h) > 3)}
        _named = {w for w in _names if w.lower() in _here or
                  any(w.lower() in h or h in w.lower()
                      for h in _here if len(h) > 3)}
        # A two-word demand can never share two words with a title that names
        # its subject once. Measured 2026-12-17: the topic "best mechanic" left
        # the core "mechanic", so every honest title for that video -- including
        # "Mechanic bills 2 hrs for a 30-min fix." -- failed an unsatisfiable
        # door, and the lane fell back to a metadata echo. Half the topic's own
        # content words, minimum one.
        _need = 2 if len(_core) >= 2 else 1
        _tether = len(_shared) >= _need or bool(_named)
        if _t.count("(") != _t.count(")") or _t.count("[") != _t.count("]"):
            return False, "unbalanced brackets"
        if _dangling_prep(_t):
            return False, "dangling preposition: the sentence never finished"
        if _unbalanced_quotes(_t):
            return False, "unbalanced quotes"
        if re.search(r"\b\w+\s+s\s+(?=\w)", _t):
            # The "reisman s scary" artifact, caught at the door even when it
            # arrives from a brain rather than from _topic_core.
            return False, "broken possessive"
        _shred = _shredded_number(_t)
        if _shred:
            # The same sweep disease on the other side: a price that lost its
            # point. "The first 0 50 soap business mistake" is live because no
            # door looked at the number.
            return False, f"broken number: {_shred!r} is a shredded price"
        if _cut_name(_t, _names):
            return False, "a name cut in half"
        if _mixed_caps(_t):
            return False, "broken capitalisation"
        if not _tether:
            return False, "names nothing the topic names"
        if _norm_words(_t) == _norm_words(topic):
            # The exact complaint: a short scraped headline is under the feed
            # budget, shouts nothing and names the right subject, so every
            # other door opens for it. It is still somebody else's click.
            return False, "topic restated: nothing was authored here"
        # The paraphrase of that complaint. Measured 2026-12-16: asked for a
        # title on "Side Hustles That Can Earn More Than Rs 10 Lakhs a Month",
        # the local brain produced "Earning 10 Lakhs Monthly via Side Hustles
        # Feasible" -- the same promise in shuffled word order, which is the
        # other channel's click wearing our font. A line may reuse the topic's
        # words, but then it has to add a shape the topic does not have: a
        # colon, a question, or a number the topic never said.
        _tw = {w for w in _norm_words(topic).split()}
        _tc = {w for w in _norm_words(_t).split() if w not in _TOPIC_STOP}
        if len(_tc) >= 4:
            def _in_topic(_w):
                return _w in _tw or any(
                    (len(_x) > 3 and (_x.startswith(_w[:4])
                                       or _w.startswith(_x[:4])))
                    for _x in _tw)
            _mine = sum(1 for _w in _tc if _in_topic(_w))
            # A colon, a question, a scene, a turn, or a number the topic
            # never said: any of these is the line saying something the
            # scraped headline did not.
            _adds_shape = any((
                re.search(r"[:?\u2014]", _t),
                re.search(r"\b(why|what|how|when|who|which)\b", _t, re.I),
                _TITLE_DEVICE_RX.search(_t),
                [n for n in re.findall(r"\d+", _t)
                 if n not in re.findall(r"\d+", str(topic or ""))]))
            if _mine / max(1, len(_tc)) >= 0.65 and not _adds_shape:
                return False, ("reworded headline: it borrows the topic's "
                               "promise and adds no shape")
        if str(niche or "").strip().lower() in \
                ContentGenerator.STORY_LANES and re.search(
                r"\$\d|with \$0|tonight with", _t, re.I):
            return False, "money grammar on a story lane"
        return True, ""
    except Exception as _e:  # noqa: BLE001
        return False, f"shape check could not run ({_e})"


def author_title(topic: str, script=None, facts: str = "", niche: str = "",
                 used=()):
    """Write the title from the context, vet it, and return (title, note).

    Candidates are the lane's own shapes filled with the topic's subject and a
    detail this machine read; used titles are refused so a night of the same
    subject cannot wear the same line twice. Every candidate passes
    title_shape_ok, then title_lint, then title_taste -- the two doors
    pick_title already had, plus the topic tether. Rank prefers a concrete
    number, then a named subject, then the search-open score (small openers
    that say who/where the viewer is). Returns ("", note) when nothing
    survives: the caller decides, this function never promotes an unvetted
    line. Never raises."""
    try:
        _core = _topic_core(topic, niche)
        if not _core:
            return "", "no subject in the topic"
        _d = _title_detail(script, facts)
        _lanes = ContentGenerator.STORY_LANES
        _is_task = str(niche or "").strip().lower() not in _lanes
        _shapes = TITLE_TASK_SHAPES if _is_task else TITLE_STORY_SHAPES
        _used = {str(u).strip().lower() for u in (used or ())}
        _fill = {"core": _core, "detail": (_d.get("detail") or ""),
                 "n": str(_d.get("num") or ""), "unit": _d.get("unit") or "",
                 "steps": _d.get("steps") or "",
                 "window": _d.get("window") or ""}
        _cands = []
        for _sh in _shapes:
            try:
                _need = re.findall(r"\{(\w+)\}", _sh)
                if any(not _fill.get(_k) for _k in _need):
                    continue  # no material for this shape: it stays untried
                _c = _sh.format(**_fill).strip()
            except Exception:  # noqa: BLE001
                continue
            if "{" in _c or "}" in _c:
                continue  # a shape whose material is missing stays out
            _c = " ".join(_c.split())
            _c = _c[:1].upper() + _c[1:]
            if _c and _c.lower() not in _used and not used_already(_c, used):
                _cands.append(_c)
        _pool = []
        for _c in _cands:
            _ok, _why = title_shape_ok(_c, topic, niche)
            if not _ok and len(_c) > TITLE_BUDGET:
                _short = shorten_for_feed(_c)
                if _short and _short != _c:
                    _ok, _why = title_shape_ok(_short, topic, niche)
                    _c = _short if _ok else _c
            if not _ok:
                continue
            if title_lint(_c)[0] != "pass":
                continue
            if not title_taste(_c)[0]:
                continue
            _pool.append(_c)
        if not _pool:
            return "", "no authored title passed shape/lint/taste"
        _best = max(_pool, key=lambda _c: (
            bool(re.search(r"\d", _c)),
            bool(_d.get("detail") and _d["detail"].lower() in _c.lower()),
            search_open_score(_c), -len(_c)))
        return _best, f"authored from {len(_pool)} vetted shape(s)"
    except Exception as _e:  # noqa: BLE001
        return "", f"author failed ({_e})"


def title_tail(text, words=5):
    """The last `words` words of a title, lowercase and unpunctuated.

    Measured 2026-12-20 on his own channel: "Paper plate making business: the
    $0 start I would use, step by step" drew 77 views, and "Paid free ai tools:
    the $0 start I would use, step by step" drew 23. The `used` door only
    refused an exact repeat, so the machine wore its own title twice in one
    week and YouTube showed the second one to the same people. The tail is the
    part that repeats.
    """
    _w = re.sub(r"[^a-z0-9 ]+", " ", str(text or "").lower()).split()
    _n = max(3, int(words or 5))
    return " ".join(_w[-_n:]) if len(_w) >= _n else ""


def used_already(cand, used):
    """Has this line -- or its shape -- already aired on this channel?"""
    _c = " ".join(str(cand or "").split()).lower()
    if not _c:
        return True
    _tail = title_tail(_c)
    for _u in (used or ()):
        _u = " ".join(str(_u or "").split()).lower()
        if not _u:
            continue
        if _c == _u or (_tail and _tail == title_tail(_u)):
            return True
    return False


def ship_title(topic: str, niche: str, script=None, research=None,
               meta=None, used=(), lab_winner: str = ""):
    """The one call the ship path makes. Returns (title, note).

    Order of honour: a title the brain wrote from the same context (local
    model, skipped when the local brain is down -- it never holds the run),
    then the authored lane grammar, then the old chooser over the lines this
    run already wrote, then the metadata title the caller was about to ship.
    Facts come from the research the run already paid for. Nothing here
    raises, and nothing here returns a line that did not pass the doors.

    `lab_winner` is the hook lab's tested line for this topic. The Atlantis
    short shipped "Atlantis launches to orbit" -- and the log says
    `Title maker: the brain wrote it from the research`, which means the wire
    line came out of THIS function's own brain lane, not out of the metadata
    echo. A lane that ranks six lines by digit/question/search-door/brevity
    hands the slot to the shortest keyword string, and the one line on the
    machine that had been tested against an audience was never even passed in.
    So: a wire brain line loses the slot to a lab winner that carries a
    promise, and only to that. Nothing is refused for being plain.
    """
    _facts = ""
    try:
        _srcs = (research or {}).get("sources") if isinstance(research, dict) \
            else None
        _facts = " ".join(str(s.get("text") or s.get("title") or "")
                          for s in (_srcs or [])[:6])[:4000]
    except Exception:  # noqa: BLE001
        _facts = ""
    _brain = []
    try:
        from script_ai import title_variants as _tv
        _brain = list(_tv(topic, niche, _facts) or [])
    except Exception:  # noqa: BLE001
        _brain = []
    _pool = []
    for _c in _brain:
        _c = " ".join(str(_c).split())
        if not _c:
            continue
        _ok, _ = title_shape_ok(_c, topic, niche)
        if not _ok:
            continue
        if title_lint(_c)[0] != "pass" or not title_taste(_c)[0]:
            continue
        _bond, _bwhy = title_names_film(_c, script, topic)
        if not _bond:
            # Shape, lint and taste are all doors the TITLE walks alone. This is
            # the door that reads the film: measured 2026-12-17 02:41, the
            # brain's "Why Your Car Needs New Tires" cleared all three for an
            # eight-line video about a radiator hose and a cabin air filter.
            print(f"   Title refused: \"{_c[:44]}\" {_bwhy}.")
            continue
        if used_already(_c, used):
            continue
        # Six lawful lines is not one line. Measured 2026-12-16, the local
        # brain's first lawful answer for the Reisman film was "Garrett
        # Reisman's underwater habitat mystery" -- the flattest of the six it
        # wrote -- and taking the first meant the lane's ranking was whatever
        # order a small model happened to emit. Prefer a line that carries a
        # number or an open question, then a line that promises anything at
        # all, then the search-open score, then brevity: the same order
        # author_title ranks its own shapes by, with the promise test
        # `pick_title` uses so the two lanes cannot disagree about what a
        # headline is. Brevity stays LAST on purpose -- "Atlantis launches to
        # orbit" won this lane once precisely because it was the shortest.
        _pool.append((_c, (
            bool(re.search(r"\d", _c)),
            bool(re.search(r"\?|\b(why|what|when|who|which)\b", _c, re.I)),
            not _title_is_wire(_c),
            search_open_score(_c), -len(_c))))
    _labC = " ".join(str(lab_winner or "").split())
    if _pool:
        _best = max(_pool, key=lambda _e: _e[1])[0]
        _hook = _script_hook_question(script)
        if (_hook and _title_is_bare_q(_best)
                and len(_hook) <= TITLE_BUDGET
                and not used_already(_hook, used)
                and title_shape_ok(_hook, topic, niche)[0]
                and title_lint(_hook)[0] == "pass"
                and bool(title_taste(_hook)[0])):
            # The brain line is the topic with its articles, auxiliary and question
            # mark removed ("Why cats land on feet during fall"), and this run's own
            # hook is that same question in complete English. The hook is walked
            # through every door the brain line used -- shape, lint, taste, budget,
            # never-used-before -- so it takes the slot on the doors, not on this
            # rule, and a hook that cannot clear them stays out of the title field.
            return _hook, ("the script asked it in English; the brain line "
                           "dropped its articles")
        if _title_is_wire(_best) and _labC:
            # The brain's best line only REPORTS. Walk the lab's tested line
            # through the same doors this lane used -- shape, lint, taste,
            # never-used-before, so a tested line buys no pass by being loud --
            # and if it clears them, let the chooser rank the whole room with it
            # added, so the script's own lines get their turn too rather than a
            # straight two-way swap. The lab's line is a HOOK shape, so it can
            # exceed the 62-character feed budget for a title: the Atlantis
            # winner was 64 and the shape door refused it, which left the wire
            # line holding the slot. One cut to the budget, the same repair
            # `pick_title` allows a long candidate, and it passed every door.
            _vars = [_labC]
            if len(_labC) > TITLE_BUDGET:
                _vars.append(shorten_for_feed(_labC, TITLE_BUDGET))
            for _labV in _vars:
                if (len(_labV) <= TITLE_BUDGET
                        and not used_already(_labV, used)
                        and title_shape_ok(_labV, topic, niche)[0]
                        and title_lint(_labV)[0] == "pass"
                        and bool(title_taste(_labV)[0])
                        and title_names_film(_labV, script, topic)[0]):
                    _alt, _an = pick_title(script or [], topic,
                                           str((meta or {}).get("title") or ""),
                                           _labV, used)
                    if _alt and not _title_is_wire(_alt):
                        return _alt, f"the lab tested it ({_an})"
                    break
        return _best, "the brain wrote it from the research"
    _t, _note = author_title(topic, script, _facts, niche, used)
    if _t:
        # Deliberately NOT put through `title_names_film`. The grammar tier writes
        # formulaic shapes over the TOPIC ("{subject}: 4 steps, no guessing"), so a
        # word or two of shape is baked into what it is; measured on the finance
        # fixture, gating it here refused every fallback the lane had and the ladder
        # landed on a raw script sentence that failed `title_shape_ok` -- which is
        # the scraped-headline echo this whole function exists to retire. The door
        # belongs on the tier that invents: the brain lane, measured 2026-12-17
        # writing "tires" into a film about a hose it had been given the lines of.
        return _t, _note
    try:
        _meta = str((meta or {}).get("title") or "").strip()
        _alt, _an = pick_title(script or [], topic, _meta, _labC, used)
        if _alt:
            return _alt, f"no authored title ({_note}); {_an}"
    except Exception:  # noqa: BLE001
        pass
    return "", f"nothing passed: {_note}"

def pick_title(script, topic: str, meta_title: str, lab_winner: str = "",
               used=()):
    """The title this run ships when the metadata step hands back the topic
    restated ("Thrift Store Furniture Flipping For Cash" -- the search phrase,
    no stake, no number, and invisible to title_taste because every rule of
    that tooth hunts shouting, salad and stuffing).

    Offers the metadata title when it is more than the topic restated;
    otherwise it offers the hook-lab winner, then the script's own hook /
    proof / step lines. Every candidate passes two doors, in this order:
    title_lint (B59 -- is it even a sentence?) then title_taste (is it worth
    clicking?). A candidate over
    the 70-character feed budget gets ONE trim and must clear both doors
    again; a candidate that fails for any other reason stays out. If every
    candidate fails, no title is returned rather than an unvetted fallback.
    Of the candidates both doors accept, the one that names who or where the
    viewer is gets the slot (measured 2026-11-05: small openers with such a
    word were still earning on day 2 in 28.6% of cases against 15.4%
    without). That score only breaks the tie the old code broke by alphabet.
    Returns (title, note) so the run log says which lane it took. Pure,
    never raises."""
    try:
        _stripP = ".,;:!?\\\"'()"

        def _wset(_s):
            return {w.strip(_stripP).lower() for w in
                    re.findall(r"\S+", str(_s or "")) if w.strip(_stripP)}

        _used = {str(u).strip().lower() for u in (used or ())}
        _meta = " ".join(str(meta_title or "").split())
        _meta_note = ""
        if _meta and _wset(meta_title) != _wset(topic):
            _cands = [_meta]
            _meta_note = "metadata title kept"
        else:
            _cands = []
            _meta_note = "topic string kept (no line carries)"
        # The lab winner rides along whatever else is in the room. Skipping it
        # because the metadata line was "not the topic" threw away the only
        # candidate on this machine that had been tested against an audience.
        _lab = " ".join(str(lab_winner or "").split())
        if _lab and _lab not in _cands:
            _cands.append(_lab)
        for _sec in ("hook", "proof", "step"):
            for _l in (script or []):
                if str((_l or {}).get("section", "")) == _sec:
                    _cands.append(str((_l or {}).get("text", "")))

        def _usable(_s):
            _s = " ".join(str(_s or "").split())
            if not _s or _s.lower() in _used:
                return False
            # B59 before B2's taste: a candidate whose shape is broken does
            # not become usable by being quiet. Taste asks whether a line is
            # worth clicking; the lint asks whether it is a sentence.
            if title_lint(_s)[0] != "pass":
                return False
            return title_taste(_s)[0]

        _pool = []
        for _c in _cands:
            _c = " ".join(str(_c).split())
            if not _c:
                continue
            if _usable(_c):
                _pool.append((_c, _meta_note if _c == _meta
                              else "shipping the tested line"))
                continue
            # One trim, and only worth trying on a line too long for the
            # feed: the trimmer is the only repair that can fix "too long",
            # and since B59 it cuts to a phrase that ends like a headline
            # rather than to a character count.
            if len(_c) > 70:
                _short = shorten_for_feed(_c)
                if _usable(_short) and _short != _c:
                    _pool.append((_short,
                                  f"trimmed to fit the feed from: "
                                  f"{_c[:44]}"))
        if _pool:
            # Taste decides who is in the room; the promise decides who speaks.
            # `search_open_score` counts the five audience doors, and a hook like
            # "the version nobody tells" opens none of them while still being the
            # line a person needs the answer to -- so it ranks third, under the
            # label test and the wire test, exactly as it did when it was the only
            # score here. max() keeps the FIRST highest, so the old order
            # (metadata line, then the lab winner, then the script's own hook)
            # still wins every tie.
            _best = max(_pool, key=lambda _p: (
                not _title_is_label(_p[0]), not _title_is_wire(_p[0]),
                search_open_score(_p[0])))
            if _title_is_label(_best[0]):
                _best = (_best[0], _best[1] + " (only a label was available)")
            elif _title_is_wire(_best[0]):
                _best = (_best[0], _best[1] + " (nothing in the room promised "
                                                  "a reason to click)")
            return _best
        return "", "no title passed lint/taste"
    except Exception as _e:  # noqa: BLE001
        return "", f"title pick skipped ({str(_e)[:40]})"


def first_comment(hook: str, proof_t: str = "") -> str:
    """LISTEN P4 reply-bait: the pinned first comment, generated from
    the hook. Asks the question the video answers + points at the
    proof timestamp. Saved to the meta sidecar for one-tap pinning
    (manual pin — the API posts, the owner disposes). Pure."""
    try:
        _h = str(hook or "").strip().rstrip(".!?")[:110]
        if not _h:
            return ""
        _ts = ""
        try:
            _t = float(str(proof_t or "").replace(":", "") or 0)
            _ts = f" (the proof lands at {proof_t})" if proof_t else ""
        except Exception:  # noqa: BLE001
            pass
        return (f"{_h} — did it land for you?{_ts} Drop your number "
                f"below, I read everything.")
    except Exception:  # noqa: BLE001
        return ""


def hook_phrase_fit(topic: str, core: str) -> bool:
    """Can this topic's own words fill the templates' "a thing you do" slot?

    Every UNI_HOOKS line reads "{core}: how I would make my first $500..." --
    the slot wants a noun phrase. A question-shaped topic collapses to a
    dangling verb ("busiest shop town has"), and the splice then goes out as
    the first sentence of the video. When the slot cannot be filled without
    mangling the language, the lab holds and the script's own hook airs; the
    hold path already exists, this just tells it to use it.
    """
    t = " ".join((topic or "").lower().split())
    core_words = (core or "").lower().split()
    if not t or not core_words:
        return False
    if t.split(" ", 1)[0].rstrip("?") in _QUESTION_LEAD:
        return False
    if core_words[-1] in _DANGLING_VERB:
        return False
    # Hook cores are labels before a colon, not complete headlines. A year or
    # marketplace name can identify the topic even when the stricter title
    # linter would reject it as a headline tail.
    _last = core_words[-1]
    if _last in _LINT_TAIL_BAD or _last in {"things", "stuff"}:
        return False
    if _LINT_BARE_NUMBER_RX.match(_last) and not re.fullmatch(r"20\d{2}", _last):
        return False
    if _LINT_HANGING_RX.match(_last):
        return False
    if (len(core_words) >= 3 and _last.endswith("ing")
            and core_words[0].endswith("ing") and core_words[0] != _last):
        return False
    return True


def hook_handshake(text: str, topic: str) -> int:
    """How many of the topic's own words this hook actually says out loud.
    Counts in any of the three tongues (it used to read [a-z]{4,} only, so
    every Arabic hook scored 0 shared words and ranked last by construction
    even when it named the topic twice)."""
    return len(hook_words(topic) & hook_words(text))


_QUESTION_LEAD = ("why", "what", "how", "should", "would", "could", "can",
                  "do", "does", "did", "is", "are", "when", "where", "who")
_DANGLING_VERB = ("has", "have", "had", "is", "are", "was", "were", "do",
                  "does", "make", "makes", "get", "gets", "need", "needs",
                  "want", "wants", "beat", "beats", "cost", "costs", "pay",
                  "pays")


#: Does this topic ask the viewer to DO something? Measured 2026-12-16 on the
#: Tech shelf: "NVIDIA unveils its most affordable tiny AI supercomputer" was
#: written with the universal pool and shipped the hook "Nvidia unveils its
#: most: the $0 start I would use, step by step." -- there is nothing to start,
#: and no $0 anything. The lane said "doing", the headline said "this happened".
#: The grammar now follows the headline, and the gate's teaching floor follows
#: the grammar (quality_gate.teach_floor), so a news item is judged on what it
#: showed rather than on how many steps it assigned.
_ACTION_RX = re.compile(
    r"(?:\bhow (?:to|do|can|much)\b|\bways?\b|\bideas?\b|\btips?\b|\bsteps?\b"
    r"|\bguides?\b|\btutorials?\b|\bstart|\bbegin|\bbuild|\bearn|\bmoney\b"
    r"|\bhustles?\b|\bbusiness\b|\bfreelanc\w*\b|\bclients?\b|\bjobs?\b"
    r"|\bcareers?\b|\bsalar\w*\b|\bincome\b|\bbudget|\bsav(?:e|es|ing)\b"
    r"|\binvest\w*\b|\brent\w*\b|\bsell\w*\b|\bflip\w*\b|\bbuy\w*\b|\bdeals?\b"
    r"|\bdiscounts?\b|\bpric\w*\b|\bcosts?\b|\bhbits?\b|\bworkouts?\b"
    r"|\broutines?\b|\bmeals?\b|\brecipes?\b|\bprep\w*\b|\bgrow\w*\b"
    r"|\bprintables?\b|\bdropshipping\b|\bchallenges?\b|\bus(?:e|es|ing)\b"
    r"|\bvs\b|\bversus\b|\bbest\b|\btop \d|\btutorial\b|\beasy\b|\bfastest?\b"
    r"|\bcheap\w*\b|\bfree\b|\bpaid\b|\$)")


# A headline that only reports who did what is not a task, whatever money it
# names. Without this precedence "OpenAI announces a $200 keyboard" and "This
# soap business sells for $15" rode the action pool and promised the viewer a
# $0 start to a thing they can only read about (measured 2026-12-16).
_REPORT_RX = re.compile(
    r"(?:\bannounc\w*\b|\bunveil\w*\b|\breveal\w*\b|\blaunch\w*\b"
    r"|\brelease\w*\b|\bdebut\w*\b|\bleak\w*\b|\bconfirm\w*\b"
    r"|\breport(?:s|ed|ing)?\b|\bsays\b|\bsaid\b|\breview\w*\b"
    r"|\bis out\b|\bfor \$?\d|\bnew (?:price|pricing|chip|tool|feature)\b"
    r"|\bwill (?:be|cost|add|drop|launch)\b)")

# ...and an instruction outranks the report: "how to get a refund after an
# airline cancels" is a task even though a headline verb sits in it.
_INSTRUCT_RX = re.compile(
    r"(?:\bhow (?:to|do|can|much)\b|\bways?\b|\bsteps?\b"
    r"|\btutorials?\b|\bguides?\b|\bideas?\b|\btips?\b|\bstart\b"
    r"|\bbegin\b|\bbuild\w*\b|\bmake\b|\bmaking\b|\bget\b|\bfix\w*\b"
    r"|\bwhat to \w+|\bwhere to \w+|\bwhen to \w+|\bwhich \w+ to \w+"
    r"|\beasy\b|\bdo this\b|\bi (?:use|did|built|tried)\b|\bmy \b)")


def topic_is_actionable(topic: str) -> bool:
    """True when the topic itself is a how-to, a product to use or a sum of
    money the viewer is being asked to earn. A headline that only reports
    ("X announces Y for $200") is False: a price tag is a fact, not a task.
    Word-boundary test on the cleaned headline (a bare substring search calls
    "because" a use-case and "stop" a ranking); never raises."""
    try:
        _t = str(topic or "").lower()
        # An instruction is a task whatever its vocabulary: "what to pack for a
        # 3-day hike" names no money word, and the writer who only looked for
        # money called it a report (measured 2026-12-16).
        if _INSTRUCT_RX.search(_t):
            return True
        if _REPORT_RX.search(_t):
            return False
        return bool(_ACTION_RX.search(_t))
    except Exception:  # noqa: BLE001
        return True


# Something a vendor ships. Without this the fallback treated every
# not-a-task headline as a report and "The Night Eiffel Climbed His Own Tower"
# lost its story frames (measured 2026-12-16 against test_honest_voice): a
# launch and a life are both not how-tos, and they are not the same film.
_PRODUCT_RX = re.compile(
    r"(?:\btools?\b|\bapps?\b|\bsoftwares?\b|\bplatforms?\b|\bmodels?\b"
    r"|\bchips?\b|\bphones?\b|\blaptops?\b|\bgadgets?\b|\bdevic\w*\b"
    r"|\bversions?\b|\bupdates?\b|\bfeatures?\b|\bextensions?\b|\bplugins?\b"
    r"|\bas a service\b|\bapi\b|\bgpt\b|\bai\b|\bbrowser\b|\bsoftware\b"
    r"|\bpricing\b|\bprice list\b|\bsubscription\b|\bplan\b|\brelease\b"
    r"|\blaunch\w*\b|\bunveil\w*\b|\bannounc\w*\b)")


def script_grammar(topic: str, niche: str) -> str:
    """'story', 'news' or 'action' -- which frame pool and which floor a run
    gets.

    A story lane is always story grammar. A doing lane writing a headline that
    only reports ("NVIDIA unveils...") gets NEWS grammar: the story frames claim
    a hidden version nobody filmed, which is a lie about a product sheet, and
    the action frames assign homework about a thing the viewer cannot do.
    A headline that names no task and no product is a NARRATIVE in a doing lane
    too ("The Night Eiffel Climbed His Own Tower" filed under Finance) — it gets
    story grammar, not the report frames. Anything else keeps the action pool."""
    try:
        if str(niche or "").strip().lower() in ContentGenerator.STORY_LANES:
            return "story"
        if not str(topic or "").strip():
            # Nothing to read is not a report. A doing lane with no headline
            # keeps the action frames it was asked for.
            return "action"
        if topic_is_actionable(topic):
            return "action"
        _t = str(topic).lower()
        return "news" if (_REPORT_RX.search(_t) or _PRODUCT_RX.search(_t)) \
            else "story"
    except Exception:  # noqa: BLE001
        return "action"


def hook_factory(topic: str, niche: str = "Finance") -> dict:
    """P-1 hook-first factory: 10 hook candidates per topic, scored by
    the house hook gate, winner + versioned hooks_vNN.md evidence file.
    Test-before-lock: the pipeline calls this BEFORE claiming the run
    lock, so hook quality is measured before a second burns. The winner
    rides in the run's sidecar (hook_lab); 0:30 retention joins outcomes
    later and judges which factory hooks hold. Pure file writes + rules,
    no AI calls, never raises."""
    import glob as _gbH
    import os as _oH
    try:
        _cg = ContentGenerator(niche or "Finance")
        try:
            # Display head (readable: "5 side hustles"), never the
            # identity bag ("i tried year" aired 10/13 — banned).
            _core = readable_core(topic or "") or (topic or "")[:40]
        except Exception:  # noqa: BLE001
            _core = (topic or "")[:40]
        _show = _core.strip() or (topic or "")[:40]
        # The audience and the country are in the topic ("... for women",
        # "... in India") and the shapes have slots for them. This factory
        # used to hand those slots the empty string, which is how a channel
        # can ship 56 videos and have exactly three of them say who they are
        # for. The script lane (ContentGenerator.generate) has always filled
        # them; the hook lane is now the same machine.
        try:
            _p = parse_topic(topic or "")
        except Exception:  # noqa: BLE001
            _p = {}
        _ctx = {"core": _show, "core_cap": _show.capitalize(),
                "core_year": _show}
        _ctx.update(audience_slots(_p, _show, "People"))
        # The lab used to test one pool for every lane: the universal pool,
        # which is an instruction to START something and carries "$0" in eight
        # of its twenty shapes. The script lane picks NARR_HOOKS for a story
        # (measured 2026-12-16); the lab did not, so its "winner of 10 tested"
        # for a Stories topic was "Man visits scary inbred: the $0 start I
        # would use, step by step." -- a side-hustle sentence attached to a
        # horror story, in the sidecar, in the first comment, and in the draft
        # prompt. Same lane split as the writer, now same lane split here.
        _grammar = script_grammar(topic or "", niche or "")
        _is_story = _grammar == "story"
        _is_gift = "gift" in str(topic or "").lower()
        _pool = (ContentGenerator.GIFT_HOOKS if _is_gift else
                 ContentGenerator.NARR_HOOKS if _is_story else
                 ContentGenerator.NEWS_HOOKS if _grammar == "news" else
                 ContentGenerator.UNI_HOOKS)
        _cands = []
        for _h in list(_pool):
            try:
                _cands.append(_h.format(**_ctx))
            except Exception:  # noqa: BLE001
                continue
        if _grammar == "action":
            _cands.append(f"Want {_show} started this week? The first move "
                          f"costs $0 and takes 20 minutes tonight.")
            _cands.append(f"This {_show} play costs $0 and fits in 2 hours "
                          f"a night, starting tonight.")
        _scored = []
        _fits = hook_phrase_fit(topic or "", _show)
        for _i, _c in enumerate(_cands):
            try:
                _ok = (bool(_cg._hook_ok(_c, topic or "")) and _fits
                       and not opens_as_command(_c))
            except Exception:  # noqa: BLE001
                _ok = False
            # Rank: gate first, then how much of the topic the hook actually
            # says, then how many search doors it opens, then template order.
            # The previous key left every passing hook tied and Python fell
            # through to comparing the strings -- so the "winner of 10 tested"
            # was whichever started earliest in the alphabet. "Busiest shop
            # town has: how I would make my first $500 in 14 days." won
            # because it began with a B.
            # Openness sits third, never first: it only breaks ties between
            # hooks that already say the topic, and it parks nothing.
            _scored.append((0 if _ok else 1, -hook_handshake(_c, topic or ""),
                            -search_open_score(_c), _i,
                            _c, 1 if _ok else 0))
        _scored.sort(key=lambda _t: _t[:4])
        _top = [_t[4] for _t in _scored[:10]]
        _scores = [_t[5] for _t in _scored[:10]]
        _fams = [hook_family(_c) for _c in _top]
        _ver = 1
        try:
            _old = _gbH.glob(_oH.path.join(
                "output", ".forge", "hooks_v*.md"))
            _nums = []
            for _f in _old:
                try:
                    _nums.append(int(_f.rsplit("_v", 1)[1].split(".")[0]))
                except Exception:  # noqa: BLE001
                    continue
            _ver = max(_nums or [0]) + 1
        except Exception:  # noqa: BLE001
            pass
        _path = ""
        _sidecar = ""
        _logged = False
        _write_error = ""
        try:
            import hashlib as _hH
            import datetime as _dtH
            import tempfile as _tfH
            _dir = _oH.path.join("output", ".forge")
            _oH.makedirs(_dir, exist_ok=True)
            _path = _oH.path.join(_dir, f"hooks_v{_ver}.md")
            _md = (f"# hooks v{_ver} ({niche}): {topic}\n\n"
                   f"winner: #1 (score {_scores[0] if _scores else 0})\n\n")
            for _i, (_c, _s, _fm) in enumerate(zip(_top, _scores, _fams), 1):
                _md += f"{_i}. [{_s}] {_fm}: {_c}\n"
            _fd, _tmp = _tfH.mkstemp(dir=_dir, suffix=".tmp")
            try:
                with _oH.fdopen(_fd, "w", encoding="utf-8") as _f:
                    _f.write(_md)
                    _f.flush()
                    _oH.fsync(_f.fileno())
                _oH.replace(_tmp, _path)
            finally:
                if _oH.path.exists(_tmp):
                    _oH.remove(_tmp)
            _blob = "\n".join(_top).encode("utf-8", "replace")
            _sidecar = _oH.path.join(_dir, f"hooks_v{_ver}.sidecar.json")
            from safe_state import write_json as _write_hook_json
            if not _write_hook_json(_sidecar, {
                    "version": _ver, "topic": topic, "niche": niche,
                    "scores": _scores, "families": _fams,
                    "winner_idx": 0,
                    "winner": _top[0] if _top else "",
                    "family": _fams[0] if _fams else "",
                    "open_tags": search_open(_top[0]) if _top else [],
                    "open_scores": [search_open_score(_c) for _c in _top],
                    "hook_judge_reason": hook_judge(
                        _top[0], topic or "", niche or "")[1] if _top else "",
                    "sha256": _hH.sha256(_blob).hexdigest()[:16],
                    "at": _dtH.datetime.now().isoformat(timespec="minutes")}):
                raise OSError("hook sidecar write failed")
            # One content truth for choices: every hook decision lands
            # in the choice log (topic, winner, family, scores, file).
            # The family is new and it is the whole point: without it the
            # retention that arrives next month cannot be attributed to a
            # kind of hook, only to one sentence.
            try:
                with open(_oH.path.join(
                        "output", ".hook_choice.jsonl"), "a",
                        encoding="utf-8") as _lf:
                    _lf.write(__import__("json").dumps(
                        {"v": _ver, "topic": topic,
                         "winner": _top[0] if _top else "",
                         "family": _fams[0] if _fams else "",
                         "families": _fams,
                         "open": search_open(_top[0]) if _top else [],
                         "scores": _scores}) + "\n")
                _logged = True
            except Exception:  # noqa: BLE001
                pass
        except Exception as _eH:  # noqa: BLE001
            # Never return an evidence path whose write failed.
            _write_error = f"{type(_eH).__name__}: {_eH}"[:180]
            if _oH.path.exists(_path):
                try:
                    _oH.remove(_path)
                except Exception:  # noqa: BLE001
                    pass
            _path = ""
            _sidecar = ""
        # DECIDE-HARDER dissent: the best loser rides with the winner
        # (what it lost on = the dissent row). All-zero scores = no hook
        # earns it: hold, don't ship applause. Applause ends as a method.
        try:
            _dissent = {}
            _passed = [(_c, _s) for _c, _s in zip(_top, _scores)
                       if _s]
            _failed = [(_c, _s) for _c, _s in zip(_top, _scores)
                       if not _s]
            if _failed:
                _dissent = {"runner_up": str(_failed[0][0])[:160],
                            "lost_on": "house hook gate",
                            "passed_n": len(_passed),
                            "failed_n": len(_failed)}
        except Exception:  # noqa: BLE001
            _dissent = {}
        try:
            _hold = not any(_scores)
        except Exception:  # noqa: BLE001
            _hold = True
        # Shorts-first validation: test top 3 hooks as Shorts before lock.
        # MrBeast/Hormozi model: 10 hooks → test top 3 as Shorts titles/first lines
        # before long-form lock. Threshold: predicted 0:30 retention >= 50%.
        _shorts_test = {}
        try:
            _top3 = _top[:3]
            _shorts_scores = []
            for _c in _top3:
                # Simulate Shorts retention: hook in 3s, payoff at 30s
                # Heuristic: power words + question + specificity + urgency
                _sw = 0
                _cl = _c.lower()
                if any(w in _cl for w in ("stop", "wait", "don't", "never", "secret", "hidden")):
                    _sw += 25  # Pattern interrupt
                if any(w in _cl for w in ("how to", "why", "what", "this ", "the ")):
                    _sw += 20  # Question/statement hook
                if any(w in _cl for w in ("$", "day", "week", "month", "year", "14", "7", "30", "90")):
                    _sw += 20  # Time-bound urgency
                if any(w in _cl for w in ("proof", "exact", "step", "system", "formula", "blueprint")):
                    _sw += 15  # Specificity
                if any(w in _cl for w in ("million", "100k", "50k", "10k", "k/mo", "scale")):
                    _sw += 15  # Scale promise
                # Cap at 95 (no hook is perfect)
                _sw = min(95, max(5, _sw))
                _shorts_scores.append(_sw)
            _shorts_test = {
                "candidates": _top3,
                "predicted_retention_30s": _shorts_scores,
                "winner_idx": int(_shorts_scores.index(max(_shorts_scores))) if _shorts_scores else 0,
                "threshold_met": max(_shorts_scores) >= 50 if _shorts_scores else False,
            }
            # Word-presence points are not a retention model: every factory
            # template contains "$" and "days", so this always scored 60-95
            # and always cleared the 50 "threshold". It must not outvote the
            # house gate -- the gate measures something, this measures nothing.
            # Kept as reported data, removed as a decision.
        except Exception:  # noqa: BLE001
            _shorts_test = {}
        return {"winner": "" if _hold else (_top[0] if _top else ""),
                "candidates": _top, "file": _path, "version": _ver,
                "scores": _scores, "families": _fams,
                "sidecar": _sidecar,
                "logged": _logged, "dissent": _dissent,
                "hold": bool(_hold or _write_error),
                "error": _write_error,
                "shorts_test": _shorts_test}
    except Exception:  # noqa: BLE001
        return {"winner": "", "candidates": [], "file": "", "version": 0}


def _arabic_hook_ok(text: str, topic: str, niche: str = "") -> bool:
    """The Arabic factory's yes/no, which IS the house rule.

    This used to be a second copy of the law: it demanded any digit and
    matched topic words with an Arabic-only character class, so it passed
    "…pays $200 in 7 days" (the invented-money promise the English pool
    banned in October) and failed an English topic it could not read. One
    rule now, in hook_judge; this name stays because the factory calls it.
    Never raises."""
    try:
        return bool(hook_judge(text, topic, niche)[0])
    except Exception:  # noqa: BLE001
        return False


def arabic_hook_factory(topic: str, niche: str = "Finance",
                        dialect: str = "MSA") -> dict:
    """Arabic hook-first factory: the same lab as hook_factory(), the same
    rule, the same shape of result, with Arabic shapes and a dialect tag.

    Three things it used to be, all gone: the candidate build and the
    scoring loop were copy-pasted inside the one function, so the second
    copy silently threw away the first; every call printed DEBUG lines into
    the owner's console; and the word-game "Shorts test" could clear a HOLD
    the house rule had just called, which is the gate obeying a scoring
    script that measures nothing. The test still runs and is still
    reported, as data.

    The shapes obey the honesty rule that was applied to the English pool in
    October and never reached this one: a number in a hook is a COST, a
    DURATION or a COUNT -- never earnings. The old set promised "pays $200
    in 7 days" and "from zero to 10,000 a month" in four dialects, and its
    own gate passed every line because all it demanded was a digit. Nobody
    behind this channel earned those numbers. Dialect: MSA | Egyptian |
    Levantine | Gulf. Never raises."""
    import glob as _gbH
    import json as _jA
    import os as _oH
    AR_HOOKS = {
        "MSA": [
            "ابدأ {core} بـ$0 وساعتين كل ليلة. جرّب خطوة واحدة الليلة.",
            "خطأ واحد في {core} يكلّفك أسبوعين. تصلحه في 20 دقيقة.",
            "{core_cap}: الطريقة التي أبدأ بها لو كان معي $0 اليوم.",
            "٥ طرق لـ{core}، كل واحدة ٣ خطوات. ابدأ بواحدة الليلة.",
            "رتّبنا {core} من الأسوأ إلى الأفضل. الأول لا يكلّف شيئاً.",
        ],
        "Egyptian": [
            "ابدأ {core} بصفر جنيه وساعتين بالليل. جرّب خطوة النهاردة.",
            "غلطة واحدة في {core} تاكل أسبوعين. تصلحها في 20 دقيقة.",
            "{core}: الطريقة اللي هبدأ بيها لو معي 25 جنيه النهاردة.",
            "٥ طرق لـ{core}، كل واحدة ٣ خطوات. جرّب واحدة بكرة.",
            "رتّبنا {core} من أسوأ لأحسن. الأول مكلفش حاجة.",
        ],
        "Levantine": [
            "بلّش {core} بصفر دولار وساعتين كل ليلة. جرّب وحدة الليلة.",
            "غلطة وحدة بـ{core} بتكلّفك أسبوعين. بتصلحها بـ20 دقيقة.",
            "{core}: هيك رح أبلش لو معي 25 دولار اليوم.",
            "٥ طرق لـ{core}، كل وحدة ٣ خطوات. جرّب وحدة هلأ.",
            "رتّبنا {core} من الأسوأ للأفضل. الأول ما بيكلّف شي.",
        ],
        "Gulf": [
            "ابدأ {core} بصفر ريال وساعتين كل ليلة. جرّب وحدة الليلة.",
            "غلطة وحدة في {core} تكلّفك أسبوعين. تصلحها في 20 دقيقة.",
            "{core}: بهالطريقة أبدأ لو معي 25 ريال اليوم.",
            "٥ طرق لـ{core}، كل وحدة ٣ خطوات. جرّب وحدة الحين.",
            "رتّبنا {core} من الأسوأ للأفضل. أول ما يكلّف شي.",
        ],
    }
    try:
        _cg = ContentGenerator(niche or "Finance")
        try:
            _core = readable_core(topic or "") or (topic or "")[:40]
        except Exception:  # noqa: BLE001
            _core = (topic or "")[:40]
        _show = _core.strip() or (topic or "")[:40]
        _ctx = {"core": _show, "core_cap": _show.capitalize(),
                "core_year": _show, "who": "", "where": "",
                "geo_tail": "", "folks": "الناس"}
        _templates = AR_HOOKS.get(dialect, AR_HOOKS["MSA"])
        _cands = []
        for _t in _templates:
            try:
                _cands.append(_t.format(**_ctx))
            except Exception:  # noqa: BLE001
                continue
        _cands.append(f"{_show}: الخطوة الأولى بـ$0 الليلة، لو معك ساعتان.")
        _cands.append(f"خطأ واحد في {_show} يكلّفك أسبوعين. تصلحه الليلة.")
        _fits = hook_phrase_fit(topic or "", _show)
        _scored = []
        for _i, _c in enumerate(_cands):
            try:
                _ok = (bool(_arabic_hook_ok(_c, topic or "", niche or ""))
                       and _fits
                       and not opens_as_command(_c))
            except Exception:  # noqa: BLE001
                _ok = False
            # Same rank law as the English factory: gate, topic words, search
            # doors, template order. Arabic shapes open the same doors when
            # the topic names a situation ("من المنزل") or a country.
            _scored.append((0 if _ok else 1, -hook_handshake(_c, topic or ""),
                            -search_open_score(_c), _i, _c, 1 if _ok else 0))
        _scored.sort(key=lambda _t: _t[:4])
        _top = [_t[4] for _t in _scored[:10]]
        _scores = [_t[5] for _t in _scored[:10]]
        _fams = [hook_family(_c) for _c in _top]
        _hold = not any(_scores)
        # DECIDE-HARDER dissent: the best loser rides with the winner, named
        # by what it lost on. (The old row compared a 0/1 score to 50, so
        # every hook was "below_threshold" and the dissent said nothing.)
        try:
            _passed = [(_c, _s) for _c, _s in zip(_top, _scores) if _s]
            _failed = [(_c, _s) for _c, _s in zip(_top, _scores) if not _s]
            _dissent = ({"runner_up": str(_failed[0][0])[:160],
                         "lost_on": "house hook gate",
                         "passed_n": len(_passed),
                         "failed_n": len(_failed)} if _failed else {})
        except Exception:  # noqa: BLE001
            _dissent = {}
        # The sort above is a TOTAL order: gate, handshake, search doors, then
        # pool index. So one topic always yields one hook, and whenever two
        # shapes tie on the scores the tie-break silently picks shape #1.
        # Measured on the production log: 21 renders of "كيف تربح من الإنترنت"
        # gave 2 distinct hooks; 12 renders of one English topic gave 1.
        # Randomize among the shapes the house gate PASSED -- variety must never
        # cross the gate, so a failing candidate is never promoted.
        _wi = 0
        try:
            _pass_idx = [i for i, _s in enumerate(_scores) if _s]
            if _pass_idx:
                _wi = random.choice(_pass_idx)
        except Exception:  # noqa: BLE001
            _wi = 0
        _win = _top[_wi] if _top else ""
        _ver = 1
        try:
            _nums = []
            for _f in _gbH.glob(_oH.path.join(
                    "output", ".forge", "hooks_v*_ar.md")):
                try:
                    _nums.append(int(_f.rsplit("_v", 1)[1].split(".")[0]))
                except Exception:  # noqa: BLE001
                    continue
            _ver = max(_nums or [0]) + 1
        except Exception:  # noqa: BLE001
            pass
        _path = _oH.path.join("output", ".forge", f"hooks_v{_ver}_ar.md")
        _sidecar = ""
        _logged = False
        try:
            import datetime as _dtA
            import hashlib as _hH
            _oH.makedirs(_oH.path.join("output", ".forge"), exist_ok=True)
            with open(_path, "w", encoding="utf-8") as _f:
                _f.write(f"# hooks v{_ver} AR ({niche}/{dialect}): {topic}\n\n")
                _f.write(f"winner: #{_wi + 1} "
                         f"(score {_scores[_wi] if _scores else 0})\n\n")
                for _i, (_c, _s, _fm) in enumerate(zip(_top, _scores, _fams),
                                                   1):
                    _f.write(f"{_i}. [{_s}] {_fm}: {_c}\n")
            _blob = "\n".join(_top).encode("utf-8", "replace")
            _sidecar = _oH.path.join(
                "output", ".forge", f"hooks_v{_ver}_ar.sidecar.json")
            with open(_sidecar, "w", encoding="utf-8") as _f:
                _f.write(_jA.dumps(
                    {"version": _ver, "topic": topic, "niche": niche,
                     "dialect": dialect, "lang": "ar", "scores": _scores,
                     "families": _fams, "winner_idx": _wi,
                     "winner": _win,
                     "family": _fams[_wi] if len(_fams) > _wi else "",
                     "open_tags": search_open(_win) if _win else [],
                     "open_scores": [search_open_score(_c) for _c in _top],
                     "hook_judge_reason": hook_judge(
                         _win, topic or "", niche or "")[1] if _win else "",
                     "sha256": _hH.sha256(_blob).hexdigest()[:16],
                     "at": _dtA.datetime.now().isoformat(
                         timespec="minutes")}, indent=1))
            with open(_oH.path.join(
                    "output", ".hook_choice.jsonl"), "a",
                    encoding="utf-8") as _lf:
                _lf.write(_jA.dumps(
                    {"v": _ver, "topic": topic, "lang": "ar",
                     "dialect": dialect, "winner": _win,
                     "family": _fams[_wi] if len(_fams) > _wi else "",
                     "families": _fams,
                     "open": search_open(_win) if _win else [],
                     "winner_idx": _wi,
                     "scores": _scores}) + "\n")
            _logged = True
        except Exception:  # noqa: BLE001
            pass
        # The Shorts word game, reported and not obeyed -- same demotion the
        # English factory got. It counts interrogatives and the digit "7",
        # both of which every shape on this shelf contains.
        _shorts_test = {}
        try:
            _shorts_scores = []
            for _c in _top[:3]:
                _sw = 0
                if any(w in _c for w in ("هل", "كيف", "ليش", "لماذا", "ماذا")):
                    _sw += 30
                if any(w in _c for w in ("٧", "7", "١٤", "14", "٣", "3", "٥",
                                         "5", "20")):
                    _sw += 20
                if any(w in _c for w in ("خطوة", "نظام", "طريقة", "خطة")):
                    _sw += 15
                _shorts_scores.append(min(95, max(5, _sw)))
            _shorts_test = {
                "candidates": _top[:3],
                "predicted_retention_30s": _shorts_scores,
                "winner_idx": (int(_shorts_scores.index(max(_shorts_scores)))
                               if _shorts_scores else 0),
                "threshold_met": (max(_shorts_scores) >= 50
                                  if _shorts_scores else False),
                "dialect": dialect,
                "note": "reported only -- word counts are not a retention "
                        "model and cannot outvote the house gate"}
        except Exception:  # noqa: BLE001
            _shorts_test = {}
        return {"winner": "" if _hold else (_top[0] if _top else ""),
                "candidates": _top, "file": _path, "version": _ver,
                "scores": _scores, "families": _fams,
                "sidecar": _sidecar, "logged": _logged,
                "dissent": _dissent, "hold": _hold,
                "shorts_test": _shorts_test, "dialect": dialect}
    except Exception:  # noqa: BLE001
        return {"winner": "", "candidates": [], "file": "", "version": 0,
                "dialect": dialect}


def topic_twins(new_topic: str, shipped_titles) -> str:
    """Title of the shipped video this topic duplicates, or ''. Never raises."""
    try:
        core = topic_core(new_topic)
        if not core:
            return ""
        for t in (shipped_titles or []):
            if t and topic_core(str(t)) == core:
                return str(t)
    except Exception:  # noqa: BLE001
        pass
    return ""


def twin_score(script, taken_lines, n: int = 6) -> float:
    """Fraction of new CONTENT lines sharing a 6-word run with ANY shipped
    line. CTAs excluded (follow-bait repeats by design). Clone sequels
    ("Part 2", "Untold Side") recycle winner DNA word-for-word (proven: 3
    Gap Framework videos shipped, viewers called it). Threshold lives with
    the caller: >0.75 (6/7 content lines) is an unmistakable twin. Never
    raises.
    """
    try:
        taken_runs = set()
        for t in (taken_lines or []):
            taken_runs |= _word_runs(str(t), n)
            if len(taken_runs) > 20000:
                break
        if not taken_runs:
            return 0.0
        flagged, total = 0, 0
        for line in script:
            if isinstance(line, dict) and line.get("section") == "cta":
                continue
            total += 1
            text = (line.get("text", "") if isinstance(line, dict) else str(line))
            if _word_runs(text, n) & taken_runs:
                flagged += 1
        return round(flagged / max(1, total), 2)
    except Exception:  # noqa: BLE001
        return 0.0


_CHAIN_STOP = {"this", "that", "these", "those", "with", "from", "your",
               "have", "will", "just", "into", "more", "what", "when",
               "they", "them", "then", "than", "here", "there", "while",
               "after", "before", "because", "every", "never", "always"}


def _stem(w: str) -> str:
    """Crude inflection fold, no NLP download: 'stores'->'store',
    'boxes'->'box', 'photos'->'photo', 'running'->'runn'. Words of 4 letters
    or fewer are left alone, so 'this'/'cost' never collapse into 'thi'/'cos'
    (a shipped video proved a naive s-strip reads broken on screen)."""
    if len(w) <= 4:
        return w
    if w.endswith("ing") and len(w) - 3 >= 4:
        return w[:-3]
    if (w.endswith("es") and w[:-2].endswith(("sh", "ch", "s", "x", "z"))
            and len(w) - 2 >= 3):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) - 1 >= 4:
        return w[:-1]
    return w


def chain_score(script) -> float:
    """Linked-ness: fraction of lines (1..7) sharing a content word with an
    earlier line. Linked scripts feel like ONE person talking; unlinked ones
    feel like 8 strangers. <0.5 warns (style, never aborts).

    Stems, not substrings: the old test called "store" and "stores" two
    different words (so a real callback scored as meandering) while letting
    "cost" link to "most" (proven: 0.43 on an expert draft whose steps DO
    revisit the shop). Same threshold, honest counting."""
    import re as _re
    texts = [(l.get("text", "") if isinstance(l, dict) else str(l))
             for l in script]
    if len(texts) < 2:
        return 1.0
    linked = 0
    for i in range(1, len(texts)):
        words = {_stem(w) for w in _re.findall(r"[a-z]{4,}", texts[i].lower())
                 if w not in _CHAIN_STOP}
        prev = {_stem(w) for w in
                _re.findall(r"[a-z]{4,}", " ".join(texts[:i]).lower())}
        if any(w in prev for w in words):
            linked += 1
    return round(linked / (len(texts) - 1), 2)


# Buyer rebrand: change these two strings and every future upload
# carries YOUR channel name. (Videos already shipped keep the old name
# baked into their YouTube descriptions — that history is yours to keep
# or edit on YouTube Studio.)
BRAND_CHANNEL = "JOJO Unlocked"
BRAND_STUDIO = "JOJO Studio"
# Burned-in @handle watermark default (top-right, every video).
# Rebrand here and every future render follows — one place, all copies.
BRAND_HANDLE = "@JojoMoneyTips"
# Money pipe: your tools site, linked in every upload description.
# Env wins (JOJO_SITE_URL); there is NO built-in fallback any more.
# Measured 2026-12-18 14:40, live: every path on the old fallback answered
# HTTP 404 — / , /tools , /portal , /api/health — because the Cloudflare dev
# tunnel is gone. brand_stamp() refused to burn it into pixels on 2026-12-14
# and with_site_promo() kept pasting it into every description anyway, so the
# machine published a dead link under every film while its own comment said
# "never a broken promise". A pipe that is not proven alive links nothing.
import os as _os_site
_raw_site = (_os_site.getenv("JOJO_SITE_URL", "") or "").strip()
# One rule for every permanent stamp: a Cloudflare dev tunnel is not an address
# a viewer can type from memory, and it can vanish without telling anyone.
SITE_URL = "" if ".workers.dev" in _raw_site.lower() else _raw_site
SITE_PROMO = f"Free creator tools: {SITE_URL}" if SITE_URL else ""


def brand_stamp() -> str:
    """The one string this studio is allowed to burn permanently into pixels.

    A description can be edited after upload; a frame cannot. So the copy that
    goes through the subtitles filter has to be something that cannot rot, and
    SITE_URL's fallback is not: "jojo-tools.joe98alan.workers.dev" is a
    Cloudflare dev tunnel, a host a viewer cannot type from memory, and on
    2026-12-14 every path probed on it (/ , /tools, /free-tools, /api/health)
    answered HTTP 404. The stamp carried a dead link at bottom-center of every
    frame of every video for the full duration.

    A URL joins the stamp only when JOJO_SITE_URL is set explicitly to a real
    host. Until then the stamp is the studio name alone -- still branding,
    never a broken promise.
    """
    base = BRAND_STUDIO.upper()
    return f"{base} • {SITE_URL}" if SITE_URL else base


def with_site_promo(text: str) -> str:
    """Append the site promo line unless already present. Idempotent:
    calling twice never doubles it. This is the unremovable stamp for
    descriptions — every publish path funnels through here.

    No live SITE_URL means nothing to stamp, and "" must not slip past
    `SITE_URL in t` — the empty string is inside every string.
    """
    t = (text or "").strip()
    if not SITE_URL or SITE_URL in t:
        return t
    return (t + "\n" + SITE_PROMO).strip()


DISCLAIMER = ("Not financial advice. Results vary — what worked here "
              "may not work for you. Past performance doesn't predict "
              "anything. Do your own homework. Voiceover is AI-narrated.")

# The narration disclosure is true of every video this machine makes, so it
# rides on every video. The financial clause is only true of a video that
# makes a money claim. Measured 2026-12-16 07:59 on the public ship
# TVzZoRBNY9Q ("Why the Swing Stops Moving", a ghost story): the description
# ended "Not financial advice. Results vary — what worked here may not work
# for you." -- a disclaimer about money on a video with no money in it, which
# tells the viewer the machine pasted its boilerplate and tells YouTube
# nothing. One stamp per kind of promise, chosen by what the copy promises.
NARRATION_STAMP = "Voiceover is AI-narrated."
_MONEY_WORDS_RX = re.compile(
    r"[$₹€£]\s?\d|\b(earn|income|salary|profit|invoice|freelance|side "
    r"hustle|money|cash|revenue|pricing|price|budget|invest|returns?)\b",
    re.I)


def makes_money_claims(text: str = "", niche: str = "") -> bool:
    """True when the copy promises money, whatever the lane label says.

    The lane is a hint and the words are the fact: a Stories lane video about
    "How To Start A Jewelry Business" makes money claims, and a Finance lane
    video that never mentions money does not.
    """
    t = f"{niche or ''} {text or ''}"
    return bool(_MONEY_WORDS_RX.search(t))


def with_disclaimer(text: str, niche: str = "") -> str:
    """Append the honesty stamp unless present. Idempotent. Enforced
    alongside the promo on every publish path: money claims ride with
    disclaimers, always, and a video that claims no money carries only the
    disclosure that is true of it."""
    t = (text or "").strip()
    if "AI-narrated" in t:
        return t
    _stamp = (DISCLAIMER if makes_money_claims(t, niche)
              else NARRATION_STAMP)
    return (t + "\n\n" + _stamp).strip()


#: Where the one honest sentence goes in a script that came off a fiction page.
#: A new row, never a splice: a reviewed line's evidence quote covers its exact
#: words, so editing a line to add a disclaimer would make a sourced sentence
#: unsourced and break the attestation digest that ships with it.
def fiction_line(topic: str = "") -> str:
    """The stamp a fiction-sourced run has to say, or "" when it need not.

    "" means the shelf this topic was read from holds no known invented-prose
    page. Never raises: a shelf it cannot read is not treated as fiction.
    """
    try:
        from research_engine import FICTION_STAMP, fiction_hosts, load_cached
        _hosts = fiction_hosts(load_cached(topic or "") or {})
        if not _hosts:
            return ""
        return FICTION_STAMP
    except Exception:  # noqa: BLE001
        return ""


def ensure_fiction_label(script, topic: str = "", niche: str = ""):
    """Put the origin on the air when the origin is a story page.

    Measured 2026-12-16 on the public short TVzZoRBNY9Q: its shelf was
    creepypasta.com plus storymirror.com, and the video that came out the other
    end was cut, titled and tagged as an event that happened. Every truth tooth
    passed it, because a fiction page is a perfect receipt for its own
    inventions. quality_gate.fiction_label_floor holds the veto; this is the
    writer's side of the same law, so the veto is a rule the machine can meet
    and not a lane it can never air again.

    Idempotent: a script that already says so is returned untouched, and a run
    with no fiction page on its shelf is not rewritten at all. Rows are built in
    whichever shape the caller's draft uses, because the storyboard validator
    reads claim_type and demonstration_required and a plain script does not
    have them.
    """
    try:
        _stamp = fiction_line(topic)
        _rows = list(script or [])
        if not _stamp or not _rows:
            return script
        from research_engine import FICTION_LABEL_RX, fiction_hosts, load_cached
        for _r in _rows:
            _t = _r.get("text") if isinstance(_r, dict) else str(_r)
            if FICTION_LABEL_RX.search(str(_t or "")):
                return script
        _hosts = fiction_hosts(load_cached(topic or "") or [])
        _named = "/".join(_hosts)[:58]
        _draft = isinstance(_rows[0], dict) and "claim_type" in _rows[0]
        if _draft:
            _new = {"section": "method", "text": _stamp,
                    "claim_type": "editorial", "support": [],
                    "support_note": (f"Names the origin this topic was read "
                                     f"from ({_named}); it claims nothing "
                                     f"about the world."),
                    "demonstration_required": {
                        "starting_state": "The last image of the story still "
                                          "holding on screen",
                        "action": "The caption card prints where the story "
                                  "came from",
                        "observable_result": f"The source {_named} is legible "
                                             f"on the card"},
                    "_src": "label"}
            # A drafted row is sealed to its own words before the storyboard is
            # written, and validate_draft_evidence compares that seal line by
            # line. An inserted row without a binding reads as tampering and
            # parks the run, so the stamp is bound the way every other row is.
            try:
                from research_engine import draft_line as _dlF
                _new["_draft_binding"] = _dlF(dict(_new)).get("_draft_binding")
            except Exception:  # noqa: BLE001
                pass
        else:
            _new = {"section": "method", "text": _stamp,
                    "keyword": shot_query("", _stamp, _topic_core(topic)),
                    "keywords": [], "emphasis": [], "_src": "label"}
        # Last, but inside the closing beats: the viewer hears what it is before
        # the video tells them what to do about it.
        _at = len(_rows)
        for _i in range(len(_rows) - 1, -1, -1):
            _sec = ""
            if isinstance(_rows[_i], dict):
                _sec = str(_rows[_i].get("section", "") or "").lower()
            if _sec in ("method", "cta"):
                _at = _i
            else:
                break
        _rows.insert(_at, _new)
        return _rows
    except Exception:  # noqa: BLE001
        return script


class ContentGenerator:
    def __init__(self, niche="Finance"):
        self.niche = (niche or "Finance").lower()
        self.templates = SCRIPT_TEMPLATES.get(self.niche, SCRIPT_TEMPLATES["finance"])
    
    def generate_script(self, topic: str, taken_lines=()) -> List[Dict]:
        # One choke point for the origin law: whatever lane or template wrote the
        # lines, a run read off a story page says so out loud.
        return ensure_fiction_label(self._script_rows(topic, taken_lines),
                                    topic, self.niche)

    def _script_rows(self, topic: str, taken_lines=()) -> List[Dict]:
        template_key = self._select_template(topic)
        if template_key == "universal":
            return self.build_universal(topic, taken_lines)
        template = self.templates[template_key]
        # Film-first (movies niche): every line pinned to the film's name.
        # "Harry Potter" in 8 lines beats "this movie" in zero. {film} slots
        # render here; lines without slots get the name prefixed below.
        film = _film_of_topic(topic) if self.niche == "movies" else ""
        # Tale-first (stories niche): same pinning via {tale}. Restates the
        # topic, never invents (empty tale = plain lines, still honest).
        tale = _tale_of_topic(topic) if self.niche == "stories" else ""

        def fresh(options):
            """Prefer a line never shipped before; fall back to least repetition."""
            unused = [o for o in options if o not in taken_lines]
            pick = random.choice(unused or options)
            if isinstance(pick, str) and film:
                pick = pick.replace("{film}", film)
            if isinstance(pick, str) and tale:
                pick = pick.replace("{tale}", tale)
            return pick

        script = []

        hook_text = fresh(template["hook"])
        if self.niche == "movies" and (not self._hook_ok(hook_text, topic)
                                       or opens_as_command(hook_text)):
            # No sourced film facts: use a neutral alternative if one passes,
            # otherwise refuse rather than replacing the film with money copy.
            _neutral = [o for o in template["hook"]
                        if not opens_as_command(o)
                        and self._hook_ok(o.replace("{film}", film), topic)]
            if not _neutral:
                return []
            hook_text = _neutral[0].replace("{film}", film)
        if not self._hook_ok(hook_text, topic) or opens_as_command(hook_text):
            # One retry with the best unused alternative — weak hooks scroll past.
            alts = [o for o in template["hook"]
                    if o not in taken_lines and o != hook_text
                    and not opens_as_command(o)]
            # Tie-broken at random on purpose: the shape score is the same for
            # most of a pool, and a stable sort hands index 0 the front on every
            # tie. Measured on the archived runs, that made the universal
            # fallback pick the same opener 100% of the time (22 of 47 shipped
            # hooks read as one sentence).
            alts.sort(key=lambda o: (-sum([
                len(o) <= 90,
                bool(__import__("re").search(r"\d", o)),
                # Compression wins: million-view Shorts hooks cluster 9-11
                # words (verified research) — shorter unused hook preferred.
                len(o.split()) <= 15,
            ]), random.random()))
            if alts and self._hook_ok(alts[0], topic):
                hook_text = alts[0]
            else:
                # Psychology fallback: never ship guru-vague from a specialty
                # template either. Force topic + $ stakes.
                try:
                    _fp = parse_topic(topic)
                    _fc = _show_core(_fp)
                    _fa = f" for {_fp['audience']}" if _fp.get('audience') else ""
                    hook_text = (f"How to start {_fc}{_fa} with $100. "
                                 f"Step 1 takes 10 minutes.")[:110]
                except Exception:  # noqa: BLE001
                    pass
        script.append({
            "text": hook_text,
            "keyword": self._map_keyword(hook_text),
            "keywords": extract_keywords(hook_text, self.niche),
            "section": "hook"
        })
        
        method_text = fresh(template["method"])
        if self.niche == "movies" and not self._payoff_ok(
                method_text, topic):
            _neutral = [o for o in template["method"]
                        if self._payoff_ok(o.replace("{film}", film),
                                           topic)]
            if not _neutral:
                return []
            method_text = _neutral[0].replace("{film}", film)
        if not self._payoff_ok(method_text, topic):
            # One retry: vague method lines bleed viewers at 0:06-0:10
            # (proven across 4 retention curves). Best concrete unused wins.
            import re as _re2
            alts = [o for o in template["method"]
                    if o not in taken_lines and o != method_text]
            # Digit count ties across most of a pool, so a bare -count sort
            # always returned the head template. Random tiebreak, same rule as
            # the hook retry above.
            alts.sort(key=lambda o: (-len(_re2.findall(r"[\d$€£%]", o)),
                                     random.random()))
            if alts and self._payoff_ok(alts[0], topic):
                method_text = alts[0]
            else:
                try:
                    _fp2 = parse_topic(topic)
                    _fc2 = _show_core(_fp2)
                    method_text = (f"The {_fc2} plan: 20 minutes a day "
                                   f"for 7 days, $0 to start.")[:110]
                except Exception:  # noqa: BLE001
                    pass
        script.append({
            "text": method_text,
            "keyword": self._map_keyword(method_text),
            "keywords": extract_keywords(method_text, self.niche),
            "section": "method"
        })
        
        _used_steps: set = set()
        for n, (step_text, step_kw) in enumerate(template["steps"], 1):
            # Step variety: hand-written steps repeat verbatim across videos
            # sharing a template (proven 5x in the 09-14 log). A shipped step
            # is replaced by a fresh topical idea — same position, new words.
            # _used_steps stops siblings copying each other (proven: steps
            # 3+4 shipped the same idea with different closers).
            if film:
                step_text = step_text.replace("{film}", film)
            if tale:
                step_text = step_text.replace("{tale}", tale)
            if step_text in taken_lines or step_text in _used_steps:
                step_text, step_kw, _cl = self._fresh_step(
                    topic, taken_lines, n, avoid=_used_steps)
                _step_tail = _cl
            else:
                _step_tail = ""
            _used_steps.add(step_text)
            _se = {"text": step_text,
                   "keyword": step_kw,
                   "keywords": extract_keywords(step_text, self.niche),
                   "section": "step",
                   "_tail": _step_tail}
            script.append(_se)
        
        proof_text = fresh(template["proof"])
        script.append({
            "text": proof_text,
            "keyword": self._map_keyword(proof_text),
            "keywords": extract_keywords(proof_text, self.niche),
            "section": "proof"
        })
        
        cta_text = fresh(template["cta"])
        script.append({
            "text": cta_text,
            "keyword": self._map_keyword(cta_text),
            "keywords": extract_keywords(cta_text, self.niche),
            "section": "cta"
        })

        if film:
            # Film-name enforcement: hook AND method must say the film.
            # A movie video that never names its film is about nothing —
            # proven by the Harry Potter render. Prefix what slips through.
            for entry in script:
                if entry["section"] in ("hook", "method"):
                    if film.lower() not in entry["text"].lower():
                        entry["text"] = f"{film}: {entry['text']}"
        if tale:
            # Tale enforcement: hook AND method must say the tale.
            # A stories video that never names it falls back to money
            # universal (proven: empty-house rendered video-call clients).
            for entry in script:
                if entry["section"] in ("hook", "method"):
                    if tale.lower() not in entry["text"].lower():
                        entry["text"] = f"{tale}: {entry['text']}"

        # Global subject guarantee: a specialty template that never names
        # its topic (proven: fitness home_workout 0/8, motivation mindset
        # 0/8) must not burn 4 minutes. Universal echoes topic words, so it
        # always covers — fall back to it instead of shipping about-nothing.
        try:
            if topic_coverage(script, topic) < 2:
                return self.build_universal(topic, taken_lines)
        except Exception:  # noqa: BLE001
            pass

        # Subject echo: lines naming nothing get an honest core tail.
        # Year rides along when the topic has one ("ai tools 2026" — the
        # digit also feeds specificity, and it's the topic's own truth).
        # Three rotated variants so four echoes never chant in unison.
        try:
            _p = parse_topic(topic or "")
            _core = _p.get("core", "")
            _yr = f" {_p['year']}" if _p.get("year") else ""
            if _core:
                _tails = _echo_tails(_show or _core, _yr, getattr(self, "niche", ""),
                                     topic or "")
                _cov_each = [topic_coverage([e], topic) for e in script]
                _used_tl = []
                for _e, _c in zip(script, _cov_each):
                    if _c == 0:
                        _nt = _pick_tail(
                            [x["text"] for x in script] + _used_tl, _tails,
                            _need_words(topic), avoid=_used_tl,
                            last=(_used_tl[-1] if _used_tl else None))
                        _used_tl.append(_nt)
                        # _set_echo holds the 110-char voice ceiling itself:
                        # a line too long to say in one breath stays as it
                        # is rather than shipping an unspeakable take.
                        if _set_echo(_e, _nt, tails=_tails):
                            _e["keywords"] = extract_keywords(
                                _e["text"], self.niche)
        except Exception:  # noqa: BLE001
            pass

        return _enforce_variety(script, topic, self.niche)

    def _fresh_step(self, topic: str, taken_lines, n: int = 1,
                    avoid=()) -> tuple:
        """Replacement step when the template's own already shipped.

        Draws from the universal idea pool (topical via parse_topic) with a
        rotated closer, skipping anything shipped AND anything already used
        by a sibling step in this video (avoid: proven — two identical
        steps shipped in one script when each call rolled independently).
        Falls back to synthesis, never empty.
        """
        from random import shuffle as _sh
        p = parse_topic(topic or "")
        ideas = audience_ideas(p)[:]
        _sh(ideas)
        taken_set = set(taken_lines or ())
        _aj = "\n".join(str(a) for a in (avoid or ()))
        closers = [" Copy it tonight.", " Log it before bed.",
                   " Do it tomorrow morning.",
                   (f" Perfect for {p['audience']}." if p["audience"] else " Start on Monday."),
                   " Repeat daily for 14 days.", " Do it ugly, do it today.",
                   " Do it again tomorrow.",
                   " Start now, thank yourself Friday."]
        _sh(closers)
        for idea, kw in ideas:
            for closer in closers:
                if idea in _aj or closer.strip(" .") in _aj:
                    continue
                cand = _step_line(f"Step {n}:", idea, closer)
                if all(idea not in str(t) for t in taken_set):
                    return cand, kw, closer
        # Pool exhausted: synthesize a novel topical step rather than
        # rerunning a shipped one (verbatim reuse trips the twin gate).
        _syn = _synth_steps(topic, p, taken_set, start=n, count=1)
        if _syn:
            return _step_line(f"Step {n}:", _syn[0]), kw, ""
        idea, kw = ideas[0]
        return _step_line(f"Step {n}:", idea, closers[0]), kw, closers[0]

    def _hook_ok(self, text: str, topic: str) -> bool:
        """Hook quality gate: payoff-first human hook. PSYCHOLOGY RULE
        (retention research): viewers decide in 0-3s on concrete stakes
        ($, time, mistake). Guru-vague ("Everyone sleeps on X", "Nobody
        teaches X") has no number, no pain, no reason to stay — REJECT.
        Requires: names a topic word AND carries a stake -- a number, a
        deadline, or a named loss/mistake.

        A digit used to be MANDATORY here. That single character class is
        why the channel shipped invented money: a truthful hook ("flipping
        thrift furniture fails when you buy cheap particle board") failed
        and the only way a writer could pass was to put a figure in the
        first breath. Stakes are what the rule is for; a number is one way
        to show them, not the only one. Money honesty lives in
        quality_gate.promise_figures and is untouched by this. Never raises.
        """
        return hook_judge(text, topic, getattr(self, "niche", ""))[0]

    # App mentality: PAYOFF-FIRST. Retention curves prove viewers survive the
    # hook (~100% at 0:06) then die on vague method lines. So line 2 must pay
    # off instantly with something concrete — a number, money, a named
    # technique — never "here are four things that work". (Bare step-counts
    # like "four/five" don't count as payoff; "three-K" does.)
    _NUMWORD = (r"\b(one|two|three|six|seven|eight|nine|ten|"
                r"hundred|thousand|million|dozen|half|double|triple)\b")

    def _payoff_ok(self, text: str, topic: str = "") -> bool:
        """Method-line gate: concrete proof in the second breath.

        Bare counts ("Three plays that pay") are NOT payoff — they are the
        0:06 cliff. Require a hard token ($, %, digit) plus a result word,
        or a money/time/result noun with a digit. Never raises.

        A number attached to a UNIT OF MEASURE is a payoff in every niche, not
        just in money. The result list below was written while the channel was
        Finance-only and recognises only dollars, days and subscribers, so a
        Tech second breath that states two real measurements — "It now
        delivers 67 TOPs and 102 GB/s bandwidth after a software boost" — read
        as a cliff, which capped the hook sub-score at 50 against a floor of 70
        and parked the run with hook_ok True / payoff_ok False (measured
        2026-12-15). The owner lifted the Finance fence the same day; this was
        the last place still enforcing it. 67 TOPS is exactly as checkable as
        $140 monthly, and a count with no unit and no money word is still
        refused, so the cliff this rule was built to catch stays caught.

        The same miscalibration, one lane over (measured 2026-12-16 on the three
        scripts that shipped that day): every one of them answered payoff_ok
        False, both Stories runs and the Finance run, because a scary story's
        second breath is a scene — "The swing swung without a breeze and without
        anyone on it" — and no instrument unit or dollar appears in it. The hook
        sub-score sat at 50 against a floor of 70 on all three, so the shape
        floor could never be reached by a story however good, and the same cap
        fed the score that ranks raw drafts before one is kept. Story lanes are
        now judged by story_beat_shows, defined in this module and used by the
        QA viewer too, so there is one copy of the rule and it asks the actual
        question: did the viewer see something, or was another list promised.
        Money and tech answers are untouched — every branch above this one runs
        ahead of it, and a Finance instance never reaches the story clause.
        """
        import re as _re
        t = (text or "")
        low = t.lower()
        _story = (str(getattr(self, "niche", "") or "").strip().lower()
                  in ContentGenerator.STORY_LANES)
        # A story refuses the shapes that cannot be a scene however many digits
        # they carry, and that has to be decided BEFORE the number branches:
        # measured on the swing script that shipped 2026-12-16, "Find a large
        # oak tree with a swing and watch it for 30 seconds at dusk" bought its
        # payoff from "30" + "seconds" two lines below. That is not a beat, it is
        # errand-work with a made-up duration stuck in it -- the exact number the
        # no-numbers rule forbids, bought back by the gate meant to catch it.
        # A receipted span of the story's own timeline ("for two weeks") is
        # untouched: none of these four patterns read it.
        if _story and (_STORY_TASK_RX.search(t)
                       or _STORY_STRUCTURE_RX.search(t)
                       or _STORY_TEASE_RX.search(t) or _STORY_SET_RX.search(t)):
            return False
        has_hard = bool(_re.search(r"[\d$€£%]", t))
        has_result = bool(_re.search(
            r"\b(pay|paid|pays|\$|profit|month|months|day|days|week|weeks|"
            r"hour|hours|minute|minutes|min|second|seconds|year|years|"
            r"views|sales|orders|downloads|traffic|clicks|followers|"
            r"subscribers|subs|24h|48h|72h|"
            r"k\b|3k|10k|14 days|7 days|60 days|90 days|20 minutes)\b", low))
        # digit + result = payoff ("$140 monthly profit", "pays in 14 days").
        # Number-word alone ("three plays") fails.
        if has_hard and has_result:
            return True
        # $ alone always counts ($3,200 setup).
        if "$" in t or "€" in t or "£" in t or "%" in t:
            return True
        # digit + unit = a measured result, any niche: throughput, capacity,
        # power, size, distance, pace. Only units an instrument can read out
        # qualify, so "10 tools", "5 steps" and "3 apps" stay the cliff this
        # rule exists to catch — a count of things earns nothing here. The unit
        # must sit against the digit: "0.5 nm process" pays off, "one of the 5
        # best editors" does not.
        if _re.search(
            r"\d[\d.,]*\s?(?:gb/s|mb/s|tb/s|gbps|tops|tflops|qops|tok/s|t/s"
            r"|ghz|mhz|khz|hz|nm|mm|km/h|mph|km|kg|kcal|bpm|ml|dpi|px"
            r"|fps|ms|wh|mah|kw|db)\b"
            r"|\d[\d.,]*\s?(?:m|g|l|w)\b", low):
            return True
        # Story lanes read the second breath as a scene, not a measurement.
        # Anything else — Finance, Business, Tech, a blank niche — ends here
        # exactly where it ended before this clause existed.
        if (str(getattr(self, "niche", "") or "").strip().lower()
                in ContentGenerator.STORY_LANES):
            return story_beat_shows(t, topic)
        return False

    def _select_template(self, topic: str) -> str:
        topic_lower = (topic or "").lower()
        # \bai\b as a real word: substrings like "millionaire"/"daily" must not
        # trigger the AI branch.
        has_ai = re.search(r"\bai\b", topic_lower) is not None
        pick = None
        # Stories with movies: most specific vocabulary wins. Story topics
        # route before film topics ("scary movie stories" is stories).
        if ("scary" in topic_lower or "horror" in topic_lower
                or "ghost" in topic_lower or "haunted" in topic_lower
                or "creepy" in topic_lower or "myth" in topic_lower
                or "legend" in topic_lower or "mystery" in topic_lower
                or "unsolved" in topic_lower or "ancient" in topic_lower):
            if ("scary" in topic_lower or "horror" in topic_lower
                    or "ghost" in topic_lower or "haunted" in topic_lower
                    or "creepy" in topic_lower):
                pick = "scary"
            else:
                pick = "myths"
            if pick in self.templates:
                return pick
        # Movies first: most specific vocabulary wins (did-you-know facts,
        # behind-the-scenes, endings, actors). Never let "code" etc. steal
        # a film topic into learn_coding again.
        if ("did you know" in topic_lower or "movie fact" in topic_lower
                or "film fact" in topic_lower or "behind the scenes" in topic_lower
                or "behind the scene" in topic_lower or "movie mistake" in topic_lower
                or "ending explained" in topic_lower or "oscar" in topic_lower):
            pick = "movie_facts"
        elif ("actor" in topic_lower or "actress" in topic_lower
                or "movie story" in topic_lower or "film story" in topic_lower
                or "hollywood" in topic_lower or "movie " in topic_lower
                or "film " in topic_lower):
            pick = "movie_stories"
        elif "chatgpt" in topic_lower or "prompt" in topic_lower or "ai tool" in topic_lower:
            pick = "ai_tools"
        elif "side hustle" in topic_lower or "extra income" in topic_lower or "9-5" in topic_lower or "after work" in topic_lower or "passive income" in topic_lower:
            pick = "side_hustle"
        elif "shopify" in topic_lower or "ecommerce" in topic_lower or "dropship" in topic_lower or "online store" in topic_lower:
            pick = "ecommerce"
        elif "freelanc" in topic_lower or "upwork" in topic_lower or "fiverr" in topic_lower or "get clients" in topic_lower:
            pick = "freelance"
        elif has_ai or "agency" in topic_lower:
            pick = "ai_agency"
        elif "digital" in topic_lower or "product" in topic_lower or "template" in topic_lower:
            pick = "digital_products"
        elif "sales" in topic_lower or "close" in topic_lower or "high ticket" in topic_lower:
            pick = "high_ticket_sales"
        elif "saas" in topic_lower or "software" in topic_lower or "mvp" in topic_lower or "no-code" in topic_lower:
            pick = "saas_mvp"
        elif ("no code" in topic_lower or "low code" in topic_lower
                or "low-code" in topic_lower or "without cod" in topic_lower
                or "without program" in topic_lower):
            # No-code tools are a product play, never a coding bootcamp.
            # business niche owns saas_mvp; elsewhere the universal adapter
            # builds it from the topic's own words (never learn_coding).
            pick = "saas_mvp"
        elif "code" in topic_lower or "coding" in topic_lower or "python" in topic_lower or "programming" in topic_lower or "developer" in topic_lower:
            pick = "learn_coding"
        elif "lose weight" in topic_lower or "weight loss" in topic_lower or "belly fat" in topic_lower or "diet" in topic_lower:
            pick = "weight_loss"
        elif "workout" in topic_lower or "muscle" in topic_lower or "gym" in topic_lower or "exercise" in topic_lower or "push up" in topic_lower:
            pick = "home_workout"
        elif "discipline" in topic_lower or "lazy" in topic_lower or "procrastinat" in topic_lower:
            pick = "discipline"
        elif "mindset" in topic_lower or "habit" in topic_lower or "millionaire" in topic_lower or "morning" in topic_lower or "motivat" in topic_lower:
            pick = "success_mindset"
        elif "meal prep" in topic_lower:
            pick = "meal_prep"
        elif "recipe" in topic_lower or "meal" in topic_lower or "cook" in topic_lower or "food" in topic_lower or "grocery" in topic_lower:
            pick = "budget_cooking"
        # The pick must exist in THIS niche (saas_mvp lives under business only).
        if pick in self.templates:
            return pick
        # No specialty match: the universal adapter builds an on-topic script
        # instead of gambling on a random unrelated blueprint.
        return "universal"

    # Honesty rule (added after the thrift-flip park): the number in a hook
    # must be a COST, a DURATION or a COUNT — something the viewer can verify
    # from their own life. It must never be an earnings figure ("$500 in 14
    # days"), because no one behind this channel earned it and the gate had no
    # way to check. Old pool: 15 of 20 hooks promised money, and _hook_ok's
    # "must contain a digit" rule actively forced the lie.
    UNI_HOOKS = [
        "{core_cap}{who}: the $0 start I would use, step by step.",
        "Guessing on {core}{who} wastes 3 evenings. One 20-minute fix, same day.",
        "The first {core}{who} mistake costs 2 weekends. Skip it like this.",
        "Start {core}{who} with $0 and 2 hours a night. Here is how.",
        "This {core}{who} takes 20 minutes a day. Here is what day 1 looks like.",
        "No audience? This {core}{who} still works. 3 steps, one weekend.",
        "{core_cap}{who} ranked worst to best. Number 1 needs one trip.",
        "How to start {core}{who} tonight with $0. Step 1 takes 10 minutes.",
        "Nobody talks about this {core}{where} shortcut. 2 hours a night, start Friday.",
        "5 {core}{where} plays, 30 days apart. Only 2 still work.",
        "{core_cap}{where} has one broken step. Fix it in 20 minutes.",
        "The {core}{who} mistake almost everyone makes in week 1. Costs $0 to avoid.",
        "3 {core_cap}{where} habits from last month. Copy number 2 tonight.",
        "No talent needed: this {core}{who} system runs on 20 minutes a day.",
        "Your first {core}{who} client starts with one 10-minute message.",
        "Side-by-side: worst {core}{who} vs best. The gap is 2 hours a week.",
        "Monday starts your {core}{who} run. Day 1 takes 10 minutes.",
        "30 days on the clock. This {core}{who} play starts with $0 tonight.",
        "Zero followers, $0 budget: this {core}{who} still runs.",
        "Do this {core}{who} for 10 minutes tonight. Tomorrow, 10 more.",
    ]
    UNI_METHODS = [
        "Three {core_year} steps, $0 to start. Do step 1 tonight.",
        "The exact {core} stack: 2 tools, 1 weekend, $0 down.",
        "Four {core} moves. The winner takes 2 hours a night.",
        "The {core_year} kit: $25 in supplies, 20 minutes a day.",
        "This {core} method runs on week 1 prep. Here are the 4 steps.",
        "The 7-day {core} sprint: $0 start, one hour a day.",
    ]
    # ---- narrative lanes -------------------------------------------------
    # Measured 2026-12-16 by generating a Sports and an Animals script with the
    # universal pool: "How to start player released tonight with $0" and
    # "Side-by-side: worst vs best. The gap is 2 hours a week". A footballer's
    # life is not a side hustle and there is nothing for the viewer to start
    # tonight; the honest-number rule pushed every lane into money grammar.
    # These frames carry a checkable quantity and a curiosity gap and promise no
    # action, because the viewer's job in a story lane is to listen.
    STORY_LANES = ("sports", "people", "animals", "stories", "movies",
                   "history", "facts", "culture")
    NARR_HOOKS = [
        "{core_cap}: three decisions, and the second one cost everything.",
        "Nobody filmed the day {core} turned. It took eleven minutes.",
        "{core_cap}: the version nobody tells, in 40 seconds.",
        "{core_cap} was a failure for six years before anyone looked twice.",
        "The {core} story has one missing year. It is this one.",
        "Everyone remembers {core}. Nobody remembers the week before.",
        "{core_cap}: what the highlight reel leaves out, in three lines.",
        "One {core} choice split it into before and after.",
        "{core_cap} worked for nine years with no credit. Then a tape surfaced.",
        "Two rooms, one {core}, and a number nobody repeated.",
    ]
    NARR_METHODS = [
        "Three moments, in order. The turn is the second one.",
        "Here is the sequence, and it begins with a rejection.",
        "Two years in four lines: the rise, the refusal, the cost.",
        "Follow the paper trail: one date, one place, one witness.",
        "Three parts: the setup, the break, and the price.",
        "Four facts, and one of them is wrong in most retellings.",
    ]
    # Nothing here may claim a receipt the run does not hold. The six that
    # were written first swore to documents, witnesses, footage and digs
    # ("Two accounts written that same year agree on the number.") -- on an
    # octopus short that is a fabricated source, and a shuffle decided whether
    # the lie shipped (measured 2026-12-16: 3 of 6 runs of one Sports script
    # carried a claim about an interview nobody read). These speak to the
    # viewer's own act of hearing; they assert nothing about the world.
    NARR_PROOFS = [
        "Say the number out loud before you repeat any of it.",
        "Hold that against what you already believed.",
        "Notice which part the retelling tends to lose.",
        "That is the piece worth doubting first.",
        "Ask who is helped by the version you heard.",
        "Keep the date and the place. The rest is framing.",
    ]
    NARR_CTAS = [
        "Follow for one story that deserves telling, every day.",
        "Name the next one. I will check the sources before I film it.",
        "Tomorrow has a bigger number. Turn on notifications.",
        "Send this to the person who keeps telling it wrong.",
        "Which part surprised you? Comment it, I read every one.",
        "One story a day. Tell me which part you doubt.",
    ]

    # ---- report grammar (a doing lane whose headline only reports) ---------
    # Measured 2026-12-16 on the Tech shelf: "NVIDIA unveils its most
    # affordable tiny AI supercomputer" was written with the action pool and
    # shipped "Nvidia unveils its most: the $0 start I would use, step by
    # step." There is no $0 anything to start, and nothing to practise tonight.
    # The story pool is also wrong for it: "the version nobody filmed" is a lie
    # about a press post. These frames promise only what a report can deliver:
    # the thing, its number, and who it lands on. No invented quantity, no
    # homework, no claim about what coverage did or hid beyond one line.
    NEWS_HOOKS = [
        "{core_cap}: what actually changed, in 40 seconds.",
        "The {core} announcement: four lines that matter.",
        "{core_cap} is out. What it is, who it is for, what it costs.",
        "The {core} story is in the details, not the launch photo.",
        "{core_cap}: the headline and the line underneath it.",
        "Three reads on {core}: the spec, the price, the catch.",
        "{core_cap} landed. Read the numbers, not the adjectives.",
        "Not the demo: what {core} means for a normal budget.",
    ]
    NEWS_METHODS = [
        "Four lines from the announcement, in the order they matter.",
        "Specs first, then the price, then who should actually care.",
        "What it does, what it costs, what it replaces.",
        "Read it in this order: the number, the catch, the alternative.",
    ]
    NEWS_PROOFS = [
        "Every line here comes from the company's own post.",
        "The announcement page says it in plain words; read it yourself.",
        "Nothing here is a review. It is what the listing states.",
        "The figures are the ones printed on the product page.",
    ]
    NEWS_CTAS = [
        "Follow for the next launch read line by line, every day.",
        "Which line matters to you? Comment it, I read every one.",
        "Save this before the reviews rewrite the story.",
        "Tomorrow there is another number. Turn on notifications.",
    ]

    GIFT_HOOKS = [
        "Ten cheap gifts{who} miss. One $25 pick wins every time.",
        "This $25 gift{who} looks like you spent $100. Here is which one.",
        "Order gifts{who} after you see this $5 card trick, not before.",
        "We compared 4 gifts{who} under $25. Only one felt premium.",
        "Your gift{who} budget is $25. This exact pick wins.",
        "One $25 gift{who} rule: buy once, impress twice.",
        "Gifts{who} under $25 ranked worst to best. Number 1 costs $19.",
        "How to nail gifts{who} in 20 minutes with $25 total.",
    ]
    GIFT_METHODS = [
        "The $25 gift{who} method: 1 pick, $5 card, free delivery.",
        "Three gift{who} steps under $25 that look like $100.",
        "The exact $25 gift{who} stack: pick, card, deliver in 7 days.",
        "This $19 gift{who} wins: 20 minutes, free shipping, done.",
    ]
    # Same honesty rule as UNI_HOOKS: the old pool promised pay ("clear real
    # money every month", "paychecks in 14 days") with no receipt behind any of
    # it, and the credibility tooth passed those lines purely because they
    # contained a digit. These carry a real, checkable quantity instead.
    UNI_PROOFS = [
        "{folks} doing this{where} start with $0 and one weekend.",
        "No lottery tickets here. Every play takes under 20 minutes.",
        "This is 10 minutes a day for 14 days, $0 to start.",
        "{folks} run these exact plays{geo_tail} 3 nights a week.",
        "28 days of showing up beats 4 years of planning.",
        "The wins started ugly 30 days ago.",
    ]
    UNI_CTAS = [
        "Your first {core} move starts tonight. Follow for one play you can run tomorrow.",
        "Pick one and start ugly tonight. Follow for tomorrow's play.",
        "Save this, share it with someone who needs it, and start today.",
        "Start play one tonight. Follow for play two tomorrow.",
        "Comment GO and I will send the starter checklist.",
        "One play a day beats ten ideas a year. Follow and start.",
    ]

    def build_universal(self, topic: str, taken_lines=(),
                          ideas_override=None) -> List[Dict]:
        """Any topic -> a script genuinely about that topic.

        Every line echoes the topic's own words, so a scouted title like
        'small business ideas for medical students' can never drift into
        an unrelated blueprint. ideas_override=[(idea, kw)]: fresh local-AI
        ideas take the step slots (dedup + tails still apply).
        """
        from random import shuffle as _sh
        p = parse_topic(topic)
        who = f" for {p['audience']}" if p["audience"] else ""
        where = f" in {p['geo']}" if p["geo"] else ""
        if ideas_override:
            # The override is another model's text about to become a spoken
            # line, so it is filtered HERE, not only where it was fetched
            # (measured 2026-11-06: 4 of the 22 videos shipped that day read
            # "Step 1: Hmm, the user wants me to list..." out loud).
            ideas = [i for i in list(ideas_override)[:4]
                     if not reasoning_leak(str(i[0] or ""))]
        else:
            ideas = audience_ideas(p)[:4]
        # GIFT FIX: gift topics have no blueprint and fell back to office
        # visuals + "gift girl women" chant. Detect gift intent first and
        # force gift-specific steps + filmable gift visuals. Never raises.
        _tl = (topic or "").lower()
        if "gift" in _tl:
            ideas = [
                ("Pick one $25 gift under their hobby, not ten cheap ones.", "wrapping gift box"),
                ("Add a $5 handwritten card, it doubles perceived value.", "handwritten gift card"),
                ("Buy in a 3-pack and split it, cost drops 40 percent.", "gift boxes stack"),
                ("Order 7 days early so delivery is free, not $12 rush.", "opening gift package"),
            ]
        if (self.niche not in ("finance", "business")
                and ideas == DEFAULT_IDEAS[:4]
                and self.niche in NICHE_FALLBACK_IDEAS):
            # The lane keeps its flavour only with lines this run may say.
            # Advice survives untouched; a statement about the subject has to
            # be in the pages the research read (see _beat_supported). What
            # is cut is not padded with the money pool -- the shortfall below
            # synthesizes from this topic's own words.
            ideas = [row for row in NICHE_FALLBACK_IDEAS[self.niche]
                     if _beat_supported(row[0], topic, self.niche)][:4]
        # Gift topics have their own filmable objects; everything else
        # searches on its own subject. The old fixed pool of office stock
        # phrases made a thrift-furniture video render a luxury boardroom,
        # and CLIP parked the cut for meaning drift (proven: two
        # semantic-mismatch(0.15) cuts, run 11:44). The four frames below
        # are the same subject shot differently, so the video still varies.
        _core_vis = _show_core(p).strip() or "small business"
        visuals = [_core_vis, f"{_core_vis} shop",
                   f"{_core_vis} people", f"{_core_vis} phone"]
        if "gift" in _tl:
            visuals = ["wrapping gift box", "opening gift package",
                       "gift boxes stack", "handwritten gift card"]
        _sh(visuals)

        # RESEARCH FIRST on a story or a report: the beats come from what the
        # run read, not from a lane's stock anecdote. An action lane keeps its
        # pool because an excerpt describes a thing and never tells the viewer
        # a move, which is what the teaching floor asks for.
        _fact_rows = []
        if topic and script_grammar(topic, self.niche or "") in ("story", "news"):
            _fact_rows = _fact_steps(topic, taken_lines, 4)
            if _fact_rows:
                ideas = [(_txt, visuals[_i % len(visuals)])
                         for _i, (_txt, _u) in enumerate(_fact_rows)]
        _factset = {str(_t) for _t, _u in _fact_rows}
        _facturl = {str(_t): str(_u) for _t, _u in _fact_rows}

        def line(text, kw, section, src="frame"):
            # _src is provenance, and the gate reads it: "frame" and "synth"
            # are lines this file wrote from the topic's own words, "pool" is
            # a hand-authored row about a subject this run may never have
            # read, "idea" is another model's sentence. Only the last two can
            # carry a fact nobody sourced.
            return {"text": text, "keyword": kw,
                    "keywords": extract_keywords(text, self.niche),
                    "section": section, "_src": src}

        # _topic_core cuts on the sentence ("5 side hustles that pay $1,250 a
        # month" -> "side hustles"); parse_topic's core cut on words and handed
        # the frames "pay month". Fall back to the parsed core when the cutter
        # has nothing to say.
        _tc = _topic_core(topic, self.niche) if topic else ""
        _show = _show_core({"core": _tc or p.get("core", "")})
        _news_grammar = script_grammar(topic or "", self.niche or "") == "news"
        if (str(self.niche or "").strip().lower() in self.STORY_LANES
                and topic):
            # A story names a SUBJECT, and the stripped core of a headline is
            # not one: "The player they released at fifteen" collapsed to
            # "player released", which then opened the video as "Player
            # released: the version nobody tells". The topic's own words, in
            # order, are the phrase a human would say.
            _raw_words = " ".join(_headline_clause(str(topic)).split()
                                  ).strip(" .:;!?-\u2014\u2013")
            # The scraper's casing is the name. Lowering the whole clause turned
            # "Lionel Messi left Barcelona" into "Lionel messi left barcelona"
            # on the story hook (measured 2026-12-16) — a proper noun is the one
            # thing a spoken subject cannot lose. Only shouting (all-caps words
            # of 4+ letters) is calmed down.
            _raw = " ".join(w.lower() if (w.isupper() and len(w) > 3) else w
                             for w in _raw_words.split())
            if 2 <= len(_raw.split()) <= 9 and len(_raw) <= 62:
                _show = _raw
        elif _news_grammar and _tc:
            # A report names a THING, and it names it the way the announcement
            # does: "NVIDIA", not the singularized "nvidia".
            _show = _tc
        # Last gate on the subject before it wears a frame. A frame opens with
        # "{subject}: the part nobody tells", so a subject that still carries a
        # seam of its own ships two colons in one line -- the paste job the
        # owner reads as garbage. Digit pairs are a clock, not a seam, and
        # "09:30" leaves here whole.
        if _show and (re.search(r"(?<!\d):|:(?!\d)", _show)
                      or ";" in _show):
            _show = _headline_clause(_show) or _show
        core_year = f"{_show} {p['year']}".strip()
        folks = p["audience"].capitalize() if p["audience"] else "People"
        # First letter only: str.capitalize() also lowers the rest, which turned
        # the searchable subject "RTX 5090 GPUs" into "Rtx 5090 gpus".
        core_cap = (_show[:1].upper() + _show[1:]) if _show else _show
        ctx = {"core": _show, "core_cap": core_cap, "core_year": core_year,
               "who": who, "where": where,
               "geo_tail": f" all over {p['geo']}" if p["geo"] else "",
               "folks": folks}

        def fresh_u(options):
            rendered = [o.format(**ctx) for o in options]
            unused = [r for r in rendered if r not in taken_lines]
            return random.choice(unused or rendered)

        random.shuffle(ideas)
        # Dedup steps against everything ever shipped: one shared idea pool
        # serves many topics, so without this 5 videos share steps verbatim.
        taken_set = set(taken_lines or ())
        fresh_ideas = [(idea, kw) for idea, kw in ideas
                       if all(idea not in str(t) for t in taken_set)]
        # Within-video uniqueness too: the same pool position must never
        # repeat inside one script (proven: Steps 1+3 identical one run).
        # Shipped ideas stay OUT (never refilled — padding with reruns
        # aborted at twin 0.86 live); shortfalls synthesize below.
        seen_ideas: set = set()
        uniq_ideas = []
        for idea, kw in fresh_ideas:
            if idea not in seen_ideas:
                seen_ideas.add(idea)
                uniq_ideas.append((idea, kw))
        # Hook gate: weak hooks scroll past. One retry, best unused first.
        import re as _re2
        _is_gift = "gift" in (topic or "").lower()
        # Three grammars, one decision (see script_grammar): a story lane
        # describes a life, a report-only headline in a doing lane describes a
        # thing that happened, and only a how-to topic earns homework frames.
        _grammar = script_grammar(topic or "", self.niche or "")
        _is_story = _grammar == "story"
        _is_news = _grammar == "news"
        if _is_gift:
            _hook_opts, _method_opts = self.GIFT_HOOKS, self.GIFT_METHODS
        elif _is_story:
            _hook_opts, _method_opts = self.NARR_HOOKS, self.NARR_METHODS
        elif _is_news:
            _hook_opts, _method_opts = self.NEWS_HOOKS, self.NEWS_METHODS
        else:
            _hook_opts, _method_opts = self.UNI_HOOKS, self.UNI_METHODS
        rendered_hooks = [o.format(**ctx) for o in _hook_opts]
        hook_text = fresh_u(_hook_opts)
        if not self._hook_ok(hook_text, topic) or opens_as_command(hook_text):
            alts = [r for r in rendered_hooks
                    if r not in taken_set and r != hook_text
                    and not opens_as_command(r)]
            # The shape score ties on almost every topic: measured on all 39
            # archived run topics, template #0 took the top score every single
            # time, and a stable sort hands the head of the list to the front
            # on a tie. That is how 22 of 47 shipped hooks opened with the same
            # sentence -- a retry meant to pick the best unused hook was a
            # constant. The score still decides which shapes are eligible;
            # among equals the choice rotates.
            alts.sort(key=lambda o: (-sum([
                len(o) <= 90, bool(_re2.search(r"\d", o)),
                len(o.split()) <= 15]), random.random()))
            if alts and self._hook_ok(alts[0], topic):
                hook_text = alts[0]
            else:
                # Last resort: never ship guru-vague. Force a concrete hook --
                # and concrete in the lane's own grammar. Forcing "$25" on a
                # football story is the shape of the complaint.
                if _is_story:
                    hook_text = (f"{core_cap}: the part nobody filmed, "
                                 f"in 40 seconds.")[:110]
                elif _is_news:
                    # A launch has no hidden version to promise. The last resort
                    # says what the next 40 seconds contain, which is the only
                    # thing a report can guarantee.
                    hook_text = (f"{core_cap}: the number, the catch, and who "
                                 f"it is for.")[:110]
                else:
                    hook_text = (f"How to start {_show}{who} with $25. "
                                 f"Step 1 takes 10 minutes.")[:110]
        # Vary the tail per step — one shared tail repeated 4x reads as trash.
        # Closer-style only (no subject core): coverage echoes own the
        # core-carrying phrases, keeping the two pools disjoint. Every
        # time anchor unique: tonight never chants across a video.
        tails = [(f" Perfect for {p['audience']}." if p["audience"]
                  else " Start on Monday."),
                 " Copy it tonight.",
                 " Log it before bed.",
                 " Repeat daily for 14 days.",
                 " Do it again tomorrow.",
                 " Start now, thank yourself Friday."]
        if _is_story:
            # A story step has nothing to start tonight. These close a beat of
            # narration instead of assigning homework (the homework tails were
            # what made a football Short read like a course upsell), and none
            # of them asserts a document, a witness or a number.
            tails = [" That is the part people skip.",
                     " Say it back before you forget it.",
                     " It lands differently in hindsight.",
                     " Small moment, big consequence.",
                     " That decision aged badly.",
                     " Everything after follows from it."]
        if _is_news:
            # A report closes a point, it does not assign a task or a date.
            # Measured 2026-12-16: "Run this nvidia unveil its 7 days straight"
            # was the tail the action pool put on a product spec.
            tails = [" That is the line to read twice.",
                     " It is on the page, not in the demo.",
                     " Compare it before you decide.",
                     " That is the number to hold them to.",
                     " Write it down next to the price.",
                     " Nothing else in the post changes that."]
        # Method gate: universal methods ("here are four X that work") are
        # exactly the 0:06 cliff. Retry for a concrete one; fall back to a
        # payoff-forced rewrite so line 2 NEVER ships vague.
        method_text = fresh_u(_method_opts)
        if not self._payoff_ok(method_text, topic):
            rendered_m = [o.format(**ctx) for o in _method_opts]
            alts = [r for r in rendered_m
                    if r not in taken_set and r != method_text
                    and self._payoff_ok(r, topic)]
            if alts:
                # alts kept pool order, so this retry always shipped the first
                # eligible method line -- the same dead rotation the hook
                # retry had. Any eligible line is fine; pick one at random.
                method_text = random.choice(alts)
            else:
                if _is_story:
                    # A story has no daily minutes to give. Force the shape the
                    # lane can honour. The line this replaced promised "3
                    # moments, in order, source named at the end" -- it talked
                    # about the telling (which story_beat_shows() refuses as a
                    # beat) and it promised a source the description never
                    # names. No leading "The": the subject is a whole phrase and
                    # often starts with its own article.
                    method_text = (f"{core_cap}: the setup, the break, "
                                   f"and what it cost.")
                elif _is_news:
                    method_text = (f"{core_cap}: the spec, the price, and who "
                                   f"it is actually for.")
                else:
                    method_text = (f"The {core_year} method: 20 minutes a day, "
                                   f"$0 to start.")
        script = [
            line(hook_text, visuals[0], "hook"),
            line(method_text, visuals[1], "method"),
        ]
        use_ideas = uniq_ideas[:4]
        _synth = []
        if len(use_ideas) < 4:
            # Pool exhausted: synthesize novel topical lines (never pad
            # with shipped ideas — that path aborted at twin 0.86 live).
            # Grammar decides WHICH synthesizer: a how-to earns errands, a
            # story or a report does not (see _synth_beats).
            _need = 4 - len(use_ideas)
            _synth = (_synth_beats(_show or p.get("core", ""), taken_set,
                                   start=len(use_ideas) + 1, count=_need,
                                   grammar=_grammar)
                      if _grammar in ("story", "news") else
                      _synth_steps(topic, p, taken_set,
                                   start=len(use_ideas) + 1, count=_need))
            _skw = (visuals[2:] + visuals)[:_need]
            use_ideas = use_ideas + list(zip(_synth, _skw))
        # Synth ideas already end in their own detail — stacking another
        # tail chants ("...daily. Log one result. Start it tonight.").
        # Pool ideas are bare and still need one. Provenance (_tail) is
        # recorded so echoes can cut exactly (no fragile re-parsing).
        _synset = set(_synth)
        # A story is not a procedure. "Step 1: The club dropped him at fifteen"
        # told a life as a five-part tutorial, which is how a football Short
        # ended up reading like a course. A report is not a procedure either:
        # the four lines of a launch are ordered by what matters, not by a task
        # the viewer has to complete.
        _nums = (["First,", "Then,", "After that,", "In the end,"]
                 if (_is_story or _is_news)
                 else [f"Step {n}:" for n in range(1, 5)])
        for n, ((idea, kw), tl) in enumerate(zip(use_ideas, tails), 1):
            tl = "" if idea in _synset else tl
            _pre = _nums[min(n, 4) - 1]
            _src = "synth" if idea in _synset else (
                "fact" if str(idea) in _factset else (
                    "idea" if ideas_override and any(
                        str(idea) == str(_o[0]) for _o in ideas_override)
                    else "pool"))
            _e = line(_step_line(_pre, idea, tl), kw, "step", _src)
            if _src == "fact":
                # The page travels with the line it fed: the receipt a human
                # (or the critic) follows when the sentence is challenged.
                _e["_src_url"] = _facturl.get(str(idea), "")
            _e["_tail"] = tl
            script.append(_e)
        _proofs = self.UNI_PROOFS
        _ctas = self.UNI_CTAS
        if _is_story:
            _proofs = self.NARR_PROOFS
            _ctas = self.NARR_CTAS
        elif _is_news:
            # UNI_PROOFS promises "$0 and one weekend" of doing; a launch
            # review has nothing to do. These point at the listing instead.
            _proofs = self.NEWS_PROOFS
            _ctas = self.NEWS_CTAS
        if self.niche == "motivation":
            _proofs = ["Ninety mornings in a row beats one perfect week.",
                        "Show up ugly for 30 days straight.",
                        "Miss once, never twice — that's the system.",
                        "Two minutes daily beats Monday motivation.",
                        "Winners start ugly. Losers wait to feel ready."]
            _ctas = ["Do morning one tomorrow. Tonight, lay it out.",
                     "Win tomorrow before bed tonight. Follow for daily fuel.",
                     "Start ugly today. Follow for daily fuel.",
                     "Tonight, lay out tomorrow. Follow and win."]
        elif self.niche == "fitness":
            _proofs = ["Ninety days of showing up beats any perfect plan.",
                       "Eight thousand steps daily. That is the workout.",
                       "Sweat daily for a month. The mirror testifies.",
                       "Three sessions a week, every week."]
            _ctas = ["Train today, not Monday. Follow for the next workout.",
                     "Do round one now. Follow for daily training.",
                     "Move for 20 minutes today. Follow for tomorrow.",
                     "Start light, stay daily. Follow for the plan."]
        elif self.niche == "food":
            _proofs = ["A week of prepped food beats a week of willpower.",
                       "Cheap, fast, and good can share one plate.",
                       "One Sunday cook-up feeds five busy days.",
                       "Home-cooked beats takeout 6 days out of 7."]
            _ctas = ["Cook one thing today. Follow for the next recipe.",
                     "Prep tonight, thank yourself Friday.",
                     "Shop once, eat well all week. Follow along.",
                     "Try one recipe today. Follow for five more."]
        script.append(line(fresh_u(_proofs), visuals[2], "proof"))
        script.append(line(fresh_u(_ctas), visuals[3], "cta"))
        # Same subject echo as the specialty path (universal drifts too —
        # proven: food fallback left proof+CTA nameless). Echoes SWAP any
        # existing tail (never stack: "Copy it tonight. A real X play."
        # chants) and use the singularized six.
        try:
            _up = parse_topic(topic or "")
            _ucore = _up.get("core", "")
            _uyr = f" {_up['year']}" if _up.get("year") else ""
            if _ucore:
                _utails = _echo_tails(_show or _ucore, _uyr,
                                      getattr(self, "niche", ""),
                                      topic or "")
                _ucov = [topic_coverage([_e], topic) for _e in script]
                _used = []
                for _e, _c in zip(script, _ucov):
                    if _c == 0:
                        # _used travels with the pick: six nameless lines and
                        # one shared core make the content-word score tie, and
                        # without the used-tails in the bag every line got the
                        # same echo (measured 2026-12-16: 6 of 8 lines ending
                        # "That's side hustle done right.").
                        _ntl = _pick_tail(
                            [x["text"] for x in script] + _used,
                            _utails, _need_words(topic), avoid=_used,
                            last=(_used[-1] if _used else None))
                        _used.append(_ntl)
                        # _set_echo (not bare _swap_echo) so a step that
                        # already recorded its own tail is cut exactly, and
                        # it holds the 110-char voice ceiling itself.
                        if _set_echo(_e, _ntl, tails=_utails):
                            _e["keywords"] = extract_keywords(
                                _e["text"], self.niche)
        except Exception:  # noqa: BLE001
            pass
        if self.niche == "movies":
            film = _film_of_topic(topic)
            if film:
                for entry in script:
                    if entry["section"] in ("hook", "method"):
                        if film.lower() not in entry["text"].lower():
                            entry["text"] = f"{film}: {entry['text']}"
        return _enforce_variety(script, topic, self.niche)
    
    def _map_keyword(self, text: str) -> str:
        kw_map = {
            "ai agency": "modern ai agency office",
            "boring business": "traditional small business office",
            "website": "outdated business website design",
            "lead capture": "high converting landing page design",
            "retainer": "monthly recurring revenue dashboard",
            "scale": "business growth chart upward",
            "digital product": "laptop showing digital product dashboard",
            "notion template": "notion workspace template design",
            "landing page": "high converting sales page design",
            "sales call": "professional sales meeting zoom",
            "gap framework": "bridge gap strategy diagram",
            "closing": "handshake business deal close",
            "saas": "saas dashboard analytics interface",
            "mvp": "minimum viable product prototype",
            "no-code": "bubble io no-code builder interface",
            "validation": "customer discovery interview",
            "launch": "product launch celebration team"
        }
        
        text_lower = text.lower()
        for key, value in kw_map.items():
            if key in text_lower:
                return value
        
        niche_defaults = {
            "finance": "luxury modern office finance",
            "business": "startup team collaboration modern",
            "tech": "futuristic technology workspace",
            "fitness": "fitness workout training",
            "motivation": "motivational sunrise success",
            "food": "delicious food cooking",
            "movies": "cinematic film projector",
            "stories": "dark moody corridor night",
            "auto": "car engine workshop detail",
            "travel": "airport window travel sunset",
            "psychology": "brain neurons abstract science",
            "history": "ancient ruins archive stone",
            "sports": "football stadium floodlights night",
            "people": "portrait stage spotlight dramatic",
            "animals": "wildlife close up nature",
            "facts": "vintage objects magnifying glass",
            "culture": "festival lanterns crowd tradition",
        }
        return niche_defaults.get(self.niche, "modern professional workspace")
    
    def generate_metadata(self, topic: str, taken_titles=()) -> Dict:
        titles = {
            "ai_agency": [
                "The AI Agency Blueprint 2026: 3 Steps, $0 Down",
                "AI Agency in 2026: The $0 Start, Step by Step",
                "Copy This AI Agency System (3 Steps)",
            ],
            "digital_products": [
                "The $27 Template Method (One Weekend)",
                "The $27 Template: 4 Steps to Shipping One",
                "One Digital Product, Four Steps",
            ],
            "high_ticket_sales": [
                "Closing $5k Deals: The Gap Framework",
                "The Gap Framework: $5k Closes on Repeat",
                "How to Close $5k Deals Without Pressure",
            ],
            "saas_mvp": [
                "Build a Micro-SaaS in 14 Days (No Code)",
                "No-Code Micro-SaaS In 14 Days (4 Steps)",
                "Launch a Micro-SaaS This Weekend",
            ],
            "side_hustle": [
                "The Two-Hour Hustle: $0 Start, 2 Nights a Week",
                "Your 9-to-5 Funds It, This Replaces It",
                "One Offer In Two Hours a Night",
            ],
            "ecommerce": [
                "The One-Product Store: $0 Start, 4 Pages",
                "One Product Store: The 4-Page Build",
                "Dropshipping That Still Prints (2026)",
            ],
            "freelance": [
                "Zero Reviews to Full Client Roster (Trust Stack)",
                "How to Land Clients Without Begging",
                "The Freelance Rate Ladder: Step by Step",
            ],
            "ai_tools": [
                "The Wrapper Method: 3 Free Tools, One Page",
                "Stop Chatting, Start Charging (AI Tools)",
                "Collect Rent on Top of AI",
            ],
            "learn_coding": [
                "The 90-Day Build: Code to Hired",
                "Learn To Code At Night: The 90-Day Plan",
                "Tutorial Hell Has an Exit (90 Days)",
            ],
            "weight_loss": [
                "The Deficit Ladder: Portion Math, Zero Misery",
                "Lose Fat Without Giving Up Foods You Love",
                "Stop Dieting Wrong (90-Day System)",
            ],
            "home_workout": [
                "The 20-Minute Stack: No Gym, Real Muscle",
                "Zero Equipment Home Workout That Works",
                "Build Muscle in Your Bedroom",
            ],
            "discipline": [
                "The Two-Minute Start Beats Motivation",
                "You're Not Lazy, Your System Is",
                "Motivation Lies, Discipline Stays",
            ],
            "success_mindset": [
                "The Identity Upgrade (4 Rules)",
                "Your Habits Can't Outgrow Your Identity",
                "Rewire Your Routine For Monday",
            ],
            "budget_cooking": [
                "Eat Like Royalty on $40 a Week",
                "The Five-Ingredient Broke-Budget Rotation",
                "Stop Ordering Takeout (Do This)",
            ],
            "meal_prep": [
                "Flavor-First Meal Prep (No Sad Lunches)",
                "5 Days of Food in Under 2 Hours",
                "Meal Prep People Actually Finish",
            ],
            "movie_facts": [
                "{film}: A Closer Look",
                "Watch {film} Scene by Scene",
                "What Do You Notice in {film}?",
            ],
            "movie_stories": [
                "{film}: Revisiting the Story",
                "A Closer Look at {film}",
                "The {film} Scene Worth Replaying",
            ],
            "scary": [
                "The Story Nobody Sleeps After",
                "Turn the Lights Down for This One",
                "Empty for Years. Nobody Stays Past Dark",
            ],
            "myths": [
                "Older Than Any Book You Own",
                "Every Culture Tells This Story",
                "They Carved It in Stone",
            ],
        }
        template_key = self._select_template(topic)
        # Topic-first base: title-cased scouted topic, YouTube-safe.
        _base_topic = " ".join(w.capitalize() for w in str(topic or "").split())
        _base_topic = _base_topic[:80] if _base_topic else "Money System That Pays"
        if template_key == "universal" or self.niche == "movies":
            # Movies get a topic-only title: no unsourced box-office, career
            # or production claim may enter through the headline.
            base = _base_topic[:95]
            options = ([base, f"A Closer Look at {base}"] if self.niche == "movies"
                       else [base, base + " (2026)", base + " That Pay"])
        else:
            options = titles.get(template_key, ["Business Blueprint 2026",
                                                "The 2026 Business Blueprint"])
            # ROOT FIX (gumball bug): template titles are generic ("Two-Hour
            # Hustle") and never name the subject. If none of the template
            # options name the topic core, build a hybrid: Topic + promise.
            # AI scripts are topical, titles must be too — or upload lies.
            try:
                _core_words = [w for w in parse_topic(topic).get("core", "").split()
                               if len(w) > 3]
                _names_generic = not any(
                    any(cw in opt.lower() for cw in _core_words)
                    for opt in options) if _core_words else True
            except Exception:  # noqa: BLE001
                _names_generic = False
            if _names_generic:
                _promise = options[0]
                # Shorten promise to a suffix ("$0 to $3k Beside a Job").
                _suffix = _promise.split(":")[-1].strip() or _promise
                _hybrid = f"{_base_topic}: {_suffix}"[:95]
                options = [_hybrid, _base_topic[:95],
                           f"{_base_topic} That Pay"[:95]] + options
        # First unused variant wins; batch runs never repeat a title.
        title = next((t for t in options if t not in taken_titles), options[0])
        if title in taken_titles:
            n = 2
            while f"{title} (Part {n})" in taken_titles:
                n += 1
            title = f"{title} (Part {n})"
        if self.niche == "movies":
            film = _film_of_topic(topic)
            if film and film.lower() not in title.lower():
                title = f"{film}: {title}"[:95]

                # Discoverability: niche category + hashtag stack + subscribe CTA.
        # First 2-3 hashtags rank in Shorts search; the rest aid browse.
        niche_tags = {
            "finance": (["money", "personalfinance", "financialfreedom"],
                        ["makemoneyonline", "sidehustle", "passiveincome", "wealth"]),
            "business": (["business", "entrepreneur", "startup"],
                         ["smallbusiness", "sidehustle", "marketing", "success"]),
            "tech": (["tech", "ai", "artificialintelligence"],
                     ["aitools", "automation", "futuretech", "software"]),
            "fitness": (["fitness", "weightloss", "workout"],
                        ["gym", "health", "fatloss", "muscle"]),
            "motivation": (["motivation", "mindset", "discipline"],
                           ["success", "habits", "selfimprovement", "goals"]),
            "food": (["food", "cooking", "recipes"],
                     ["mealprep", "budgetmeals", "healthyfood", "kitchen"]),
            "movies": (["movies", "didyouknow", "moviefacts"],
                       ["behindthescenes", "hollywood", "cinema", "films"]),
            "stories": (["stories", "scarystories", "myths"],
                        ["horror", "legends", "mystery", "storytime"]),
            "auto": (["cars", "cartips", "automotive"],
                     ["usedcar", "maintenance", "driving", "carfacts"]),
            "travel": (["travel", "traveltips", "budgettravel"],
                       ["solotravel", "airport", "destinations", "travelguide"]),
            "psychology": (["psychology", "brain", "habits"],
                           ["mentalhealth", "memory", "behaviour", "selfimprovement"]),
            "history": (["history", "ancient", "historicalfacts"],
                        ["ancienthistory", "civilization", "archaeology", "onthisday"]),
            "sports": (["football", "soccer", "sports"],
                       ["athlete", "transfer", "matchday", "sportsstory"]),
            "people": (["biography", "profile", "story"],
                       ["risetofame", "career", "icon", "life"]),
            "animals": (["animals", "wildlife", "nature"],
                        ["animalfacts", "ocean", "species", "documentary"]),
            "facts": (["facts", "didyouknow", "funfacts"],
                      ["explained", "origin", "number", "trivia"]),
            "culture": (["culture", "tradition", "heritage"],
                        ["festival", "history", "world", "customs"]),
        }
        niche_lc = self.niche.lower()
        primary, extra = niche_tags.get(niche_lc, (["shorts"], ["viral"]))
        hashtags = ["shorts"] + primary + extra
        # P3 scored hashtags: winner-words from YOUR channel (flywheel
        # signals) float to the front; the shelf order stays as fallback.
        # Proof-first: tags that held retention outrank generic ones.
        try:
            from analytics_engine import load_signals as _lsH
            _sig = _lsH() or {}
            if _sig:
                hashtags = sorted(
                    hashtags,
                    key=lambda _t: (-float(_sig.get(str(_t).lower(), 0)),
                                    hashtags.index(_t)))
        except Exception:  # noqa: BLE001
            pass
        channel_lines = {
            "finance": (f"Daily profit systems from {BRAND_CHANNEL}.",
                        "Subscribe for a new money Short every day."),
            "business": (f"Daily business systems from {BRAND_CHANNEL}.",
                         "Subscribe for a new business Short every day."),
            "tech": (f"Daily AI systems from {BRAND_CHANNEL}.",
                     "Subscribe for a new tech Short every day."),
            "fitness": (f"Daily fitness systems from {BRAND_CHANNEL}.",
                        "Subscribe for a new workout Short every day."),
            "motivation": (f"Daily mindset fuel from {BRAND_CHANNEL}.",
                           "Subscribe for a new motivation Short every day."),
            "food": (f"Daily budget cooking from {BRAND_CHANNEL}.",
                     "Subscribe for a new food Short every day."),
            "movies": (f"Daily movie facts from {BRAND_STUDIO}.",
                       "Subscribe for a new movie Short every day."),
            "stories": (f"Daily chills and legends from {BRAND_STUDIO}.",
                        "Subscribe for a new story Short every day."),
            "auto": (f"Daily car truth from {BRAND_CHANNEL}.",
                     "Subscribe for a car Short that saves you money every day."),
            "travel": (f"Daily travel sense from {BRAND_CHANNEL}.",
                       "Subscribe for a travel Short every day."),
            "psychology": (f"Daily mind mechanics from {BRAND_CHANNEL}.",
                           "Subscribe for a psychology Short every day."),
            "history": (f"Daily history from {BRAND_CHANNEL}.",
                        "Subscribe for a history Short every day."),
            "sports": (f"Daily football stories from {BRAND_CHANNEL}.",
                       "Subscribe for a sports Short every day."),
            "people": (f"Daily lives worth knowing about from {BRAND_CHANNEL}.",
                       "Subscribe for a people Short every day."),
            "animals": (f"Daily wildlife facts from {BRAND_CHANNEL}.",
                        "Subscribe for an animal Short every day."),
            "facts": (f"Daily facts that survive the footnote from {BRAND_CHANNEL}.",
                      "Subscribe for a fact Short every day."),
            "culture": (f"Daily culture and customs from {BRAND_CHANNEL}.",
                        "Subscribe for a culture Short every day."),
        }
        _cl = channel_lines.get(niche_lc)
        if _cl is None:
            # An unmapped lane must not inherit the money identity the owner
            # closed. The old fallback was channel_lines["finance"], so every
            # lane added after it (Health, Science, anything the director
            # rotates in tomorrow) shipped "Daily profit systems ... a new
            # money Short every day" in its own description.
            _word = str(niche_lc or "").strip().lower() or "story"
            _art = "an" if _word[:1] in "aeiou" else "a"
            _cl = (f"Daily {_word} from {BRAND_STUDIO}.",
                   f"Subscribe for {_art} {_word} Short every day.")
        line1, line2 = _cl
        # W-2: promo rides the lane registry (main = house site; chan-2
        # stamps its own or nothing — never main's pipe).
        try:
            from channels import channel_promo as _cpM
            _promo = str(_cpM() or "").strip() or SITE_PROMO
        except Exception:  # noqa: BLE001
            _promo = SITE_PROMO
        description = (
            f"{title}\n\n"
            # "Stop the fluff." used to open every description: the writer's
            # own filler list bans "no fluff"/"zero fluff" in a script, so the
            # machine shipped the trash it forbids, and it said nothing the
            # lane's own line does not say better.
            f"{line1}\n"
            f"{line2}\n"
            f"{_promo}\n\n"
            + " ".join(f"#{t}" for t in hashtags)
        )
        categories = CATEGORY_BY_LANE
        _mid = MID_TAGS.get(niche_lc)
        if _mid is None:
            # Same class as the tagline fallback above: an unmapped lane used
            # to inherit MID_TAGS["finance"], so a Health short shipped
            # #makemoneyonline and #passiveincome and YouTube filed it in the
            # money shelf the channel is trying to leave.
            _flat = niche_lc.replace(" ", "")
            _mid = [_flat, f"{_flat} shorts", "explained"]
        tags = ([self.niche, "shorts"]
                + _mid
                + primary + extra)
        # YouTube gives a video one tag list and 500 characters of it. The
        # shelf above meets twice: "business" and "startup" each arrived from
        # mid_tags AND from primary (proven: every Business render carries 14
        # tags of which 2 are duplicates of tags it already has). Keep the
        # spaced/unspaced pairs -- those are different searches -- but drop
        # the exact repeats.
        tags = dedupe_tags(tags)

        return {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": categories.get(niche_lc, "22"),
            # DECIDE-HARDER dissent: the rejected variants ride along
            # (taken ones + why the winner won). No silent coronation.
            "title_dissent": {
                "rejected_taken": [t for t in options
                                   if t in taken_titles][:5],
                "rule": "first-unused wins",
            },
        }

if __name__ == "__main__":
    gen = ContentGenerator("Finance")
    script = gen.generate_script("AI Agency")
    for s in script:
        print(f"[{s['section']}] {s['text'][:60]}... | KW: {s['keyword']} | Tags: {s['keywords']}")
    print("\nMeta:", gen.generate_metadata("AI Agency"))