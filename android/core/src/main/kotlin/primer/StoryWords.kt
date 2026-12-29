package primer

/** Only approved story words may steer generation. They can match the spoken phrase. */
object StoryWords {
    const val MAX_WORDS = 40
    private val scene = """
        bear bears teddy teddies cub cubs dinosaur dinosaurs dino dinos dragon dragons
        unicorn unicorns monster monsters fairy fairies princess prince knight pirate robot robots
        dog dogs puppy puppies cat cats kitty kittens kitten bunny bunnies rabbit rabbits
        mouse mice rat hamster squirrel squirrels fox foxes wolf wolves deer hedgehog raccoon
        horse horses pony ponies cow cows sheep lamb goat goats pig pigs piggy piggies
        duck ducks duckling goose geese chicken chick chicks bird birds owl owls butterfly
        butterflies bee bees ladybug bug bugs spider spiders snail snails worm worms
        elephant elephants giraffe giraffes lion lions tiger tigers zebra zebras monkey monkeys
        panda pandas koala kangaroo hippo rhino penguin penguins seal polar
        fish fishes shark sharks whale whales dolphin dolphins turtle turtles frog frogs
        octopus crab crabs jellyfish seahorse crocodile alligator snake snakes
        baby babies wizard mermaid superhero astronaut
        banana bananas apple apples fruit pear pears strawberry strawberries grapes watermelon
        carrot carrots cake cakes cupcake cupcakes cookie cookies ice cream pizza cheese
        bread sandwich pancakes chocolate milk honey lemon candy soup noodles juice
        hat hats boots shoes socks scarf crown cape dress pajamas glasses umbrella bow
        ball balls balloon balloons bubbles bubble kite kites drum drums trumpet guitar
        toy toys blocks blanket pillow bed book books basket box boxes button buttons
        car cars truck trucks tractor bus train trains choo plane airplane rocket rockets
        spaceship boat boats ship submarine bike bicycle scooter wagon wheel wheels
        castle castles tower bridge slide swing swings trampoline tunnel tent treehouse
        tree trees flower flowers grass garden forest woods jungle farm barn
        mountain mountains hill hills cave caves river lake pond waterfall beach sand
        ocean sea island underwater water mud puddle puddles snow snowman rain raining
        rainbow rainbows cloud clouds sky sun sunshine moon star stars planet planets
        space galaxy comet night day morning sunset storm wind lightning
        fly flies flying float floats floating swim swims swimming splash splashes splashing
        jump jumps jumping hop hops hopping bounce bouncing run runs running walk walking
        dance dances dancing sing sings singing play plays playing hide hiding seek
        eat eats eating drink drinking sleep sleeps sleeping nap napping dream dreaming
        ride rides riding drive driving sail sailing slide sliding climb climbing
        roll rolling spin spinning tumble tumbling chase chasing catch catching
        hug hugs hugging laugh laughing smile smiling giggle giggling roar roaring
        bark barking meow moo quack woof oink beep toot zoom zooming
        build building dig digging paint painting draw drawing bake baking cook cooking
        wear wearing hold holding carry carrying blow blowing throw throwing
        picnic party magic adventure treasure parade race racing
    """.trim().split(Regex("\\s+")).toSet()

    private val modifiers = """
        no not never without instead more less fewer another again only all many lots
        one two three four five six seven eight nine ten dozen both pair couple
        big bigger biggest huge giant gigantic tiny little small smaller tall long short
        round square pointed soft fluffy fuzzy furry hairy spiky bumpy smooth shiny
        sparkly glittery glowing bright dark colorful colourful striped spotted polka dots
        red blue green yellow orange pink purple brown black white gray grey gold silver
        silly funny goofy wobbly wiggly bouncy squishy sleepy happy sad excited surprised
        cute pretty sweet friendly brave gentle kind loud quiet fast slow super extra very really
        magical invisible upside down backwards together alone
        in on under above below behind beside between near next over through around
        inside outside into out off up down across from to at with and or but of
        for by like as than then now too also that this it its they them
        he she him a an the is are be can could would should will do does
        i me we some want wants wanna wish lets let make makes turn give put add have has
        see show look go goes get going need please yes yeah okay ok
    """.trim().split(Regex("\\s+")).toSet()

    // A narrower acoustic search helps slower devices decode while the button is held.
    // This is the positive vocabulary, not a claim that recognition is always correct.
    fun decoderVocabulary(): List<String> = (scene + modifiers).sorted()

    private val aliases = mapOf(
        "1" to "one", "2" to "two", "3" to "three", "4" to "four", "5" to "five",
        "6" to "six", "7" to "seven", "8" to "eight", "9" to "nine", "10" to "ten",
        "dinasaur" to "dinosaur", "dinosaw" to "dinosaur",
        "nana" to "banana", "bananna" to "banana",
        "wabbit" to "rabbit", "wabbits" to "rabbits", "wain" to "rain",
        "bearsies" to "bears",
        "elefant" to "elephant", "giraff" to "giraffe", "pwetty" to "pretty",
        "don't" to "do not", "dont" to "do not", "can't" to "can not",
        "let's" to "lets", "it's" to "it is", "i'd" to "i would",
    )
    private val filler = setOf("um", "uh", "umm", "uhh", "hmm", "oh", "wow")
    private val separators = Regex("[ ,.!?]+")
    private val requests = setOf("want", "wanna", "wish", "like", "need")
    private val questions = setOf("can", "could")
    private val questionVerbs = setOf("have", "get", "see", "add", "make", "put", "show", "give", "do")
    private val requestVerbs = setOf("show", "give", "let")

    fun suggestion(transcript: String): String? {
        if (transcript.length !in 1..240) return null
        if (transcript.any { it !in 'a'..'z' && it !in 'A'..'Z' && it !in '0'..'9' && it !in " ,.!?'’" }) {
            return null
        }
        val tokens = transcript.lowercase().replace('’', '\'').split(separators).filter { it.isNotEmpty() }
        // Vosk repeatedly heard "there's" for "bears" in these two short requests.
        if (tokens == listOf("more", "there's")) return "more bears"
        if (tokens == listOf("no", "more", "there's")) return "no more bears"
        val words = mutableListOf<String>()
        for (token in tokens) {
            if (token in filler) continue
            // "Nana" can also refer to a family member.
            if (token == "nana" && words.lastOrNull() !in articles) return null
            val phrase = aliases[token] ?: token
            for (word in phrase.split(' ')) {
                if (word !in scene && word !in modifiers) return null
                words.add(word)
                if (words.size > MAX_WORDS) return null
            }
        }
        val lastScene = words.indexOfLast { it in scene }
        if (lastScene < 0) return null
        // Keep first-person requests, but reject descriptions of the speaker's life.
        for ((index, word) in words.withIndex()) {
            val previous = words.getOrNull(index - 1)
            val next = words.getOrNull(index + 1)
            when (word) {
                "i", "we" -> {
                    val wouldLike = next == "would" && words.getOrNull(index + 2) == "like"
                    val question = previous in questions && next in questionVerbs
                    if (next !in requests && !question && !wouldLike) return null
                }
                "me" -> if (previous !in requestVerbs) return null
                in quantities -> {
                    if (next in quantities || index > lastScene || previous == "at") return null
                }
            }
        }
        return words.joinToString(" ").takeIf { it.length <= 240 }
    }

    private val articles = setOf("a", "an", "the")
    private val quantities = setOf("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
}
