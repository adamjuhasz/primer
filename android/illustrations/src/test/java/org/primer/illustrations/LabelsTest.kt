package org.primer.illustrations

import com.google.gson.JsonParser
import org.junit.Assert.*
import org.junit.Test

class LabelsTest {
    private fun parse(text: String) = Labels.parse(JsonParser.parseString(text))
    private val cup = Hotspot("Cup", Box(400, 500, 600, 650))
    private val bear = Hotspot("Bear", Box(200, 100, 800, 900))

    @Test fun labelsAreLocalAndSurviveRoundTrip() {
        val parsed = parse("""[
            {"label":"little BLUE tea-cup","box":[400,500,600,650]},
            {"label":"Blue teacup","box":[400,500,600,650]},
            {"label":"  Golden  Moon ","box":[0,0,200,200]},
            {"label":"WATER DROPLETS","box":[970,950,1000,1000]},
            {"label":"coral scarf","box":[250,310,560,410]}
        ]""")
        assertEquals(cup, parsed.first())
        assertEquals(listOf("Cup","Moon","Drop","Scarf"), parsed.map { it.label })
        assertEquals(parsed, parse(Labels.encode(parsed)))
        assertEquals("[]", Labels.encode(emptyList()))
        assertEquals("Drop", identify(parsed,479f,639f))
    }

    @Test fun unknownAndMalformedItemsCannotSupplyDisplayTextOrHideValidSiblings() {
        for (bad in listOf("null", "true", "{}", "1", "\"cup\"")) assertTrue(parse(bad).isEmpty())
        val boxes = listOf("{}", "null", "[1,2,3]", "[1,2,30,40,50]", "[-1,2,30,40]", "[0,0,1001,30]",
            "[0,0,30,1001]", "[10,2,10,40]", "[20,50,10,30]", "[0,0,1000,1000]", "[15,2,16,40]",
            "[null,2,30,40]", "[1.1,2,30,40]", "[1,2,30,4e1]", "[1,2,30,\"40\"]", "[1,2,true,40]")
        for (box in boxes) assertTrue(parse("""[{"label":"star","box":$box}]""").isEmpty())
        val parsed = parse("""[
            null, [], {}, {"label":false,"box":[1,2,30,40]},
            {"label":"Bear","box":[1,2,30,40]},
            {"label":"show this text","box":[1,2,30,40]},
            {"label":"star","box":[1,2,30,40],"extra":"x"},
            {"label":"cup","box":[400,500,600,650]}
        ]""")
        assertEquals(listOf(cup), parsed)
        assertThrows(IllegalArgumentException::class.java) {
            Labels.encode(listOf(Hotspot("untrusted text", cup.box)))
        }
    }

    @Test fun continuationNounsAreRecognizedAndResultCountIsBounded() {
        val nouns = listOf("tiny golden star","small blue teacup","green leaf boat","shiny bronze acorn",
            "bell","fluffy white feather","glowing pear lantern","pink spiral shell","little butterfly kite",
            "silver dandelion seed","fern")
        val json = nouns.joinToString(prefix="[", postfix="]") { """{"label":"$it","box":[1,2,30,40]}""" }
        assertEquals(listOf("Star","Cup","Boat","Acorn","Bell","Feather","Lantern","Shell","Kite","Seed"),
            parse(json).map { it.label })
    }

    @Test fun smallestExactHitWinsEvenNearAnotherItem() {
        for (items in listOf(listOf(cup,bear), listOf(bear,cup))) {
            assertEquals("Cup", identify(items,192f,320f))
            assertEquals("Cup", identify(items,287.9f,415.9f))
            assertEquals("Bear", identify(items,288f,400f))
            assertEquals("Bear", identify(items,193f,416f))
            assertNull(identify(items,20f,20f))
        }
    }

    @Test fun proximityIsLocalAndNeverExtendsOutsidePage() {
        val items = listOf(cup, Hotspot("Star",Box(620,500,680,600)))
        assertEquals("Cup",identify(items,182f,330f))
        assertNull(identify(items,181f,330f))
        assertNull(identify(items,184f,312f))
        assertEquals("Cup",identify(items,289f,330f))
        assertEquals("Star",identify(items,296f,330f))
        val edge = listOf(Hotspot("Moon",Box(900,900,1000,1000)))
        assertNull(identify(edge,480f,639f))
        assertNull(identify(edge,479f,640f))
        assertNull(identify(edge,Float.NaN,639f))
        assertNull(identify(edge,479f,Float.POSITIVE_INFINITY))
    }
}
