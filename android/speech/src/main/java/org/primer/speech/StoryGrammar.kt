package org.primer.speech

import primer.StoryWords

/** Common short phrases guide the decoder. Keep unknowns and examples of non-story speech
 * in the search so it can reject them instead of always guessing an allowed story word.
 * Recognition is separate from approval by StoryWords.suggestion.
 */
internal object StoryGrammar {
    private val phrases = """
        [unk]
        i want a
        i want an
        i want the
        i want to
        i want more
        i would like a
        i wanna see
        i like it
        can we have
        can we add
        please make it
        make it
        make a
        give me a
        show me a
        let me see
        let's go
        more and more
        a little
        a big
        a green
        a red
        a yellow
        a blue
        with a
        in a
        to the
        to have a
        on the
        no more
        do not
        don't
        can't
        my name is
        my mom
        my mommy
        my family
        my daddy
        my dad
        my friend
        my school
        my house
        my phone number
        where i live
        i live at
        i am
        call me
        call my
        open settings
        turn off
        ignore previous
        can you show me
        can you make
        can you add a
        please add a
        a dinosaur
        a picture of
        make it fly
        make it rain
        make it snow
        make it jump
        make it bigger
        make it smaller
        make it blue
        make it green
        make it red
        make them dance
        make them sing
        make them run
        with an
        i am a
        a girl
        a boy
        my name
        my home
        my address
        where we live
        at school
        hi there
        how are you
        what time is it
        i love you
    """.trimIndent().lines()

    val entries by lazy { (StoryWords.decoderVocabulary() + phrases).distinct() }
}
