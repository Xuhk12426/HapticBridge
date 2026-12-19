package dev.kishilab.diagnostics;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Callers bound input bytes. Reject deep nesting and ambiguous duplicate fields. */
public final class BoundedJson {
    private static final java.util.regex.Pattern NUMBER =
            java.util.regex.Pattern.compile("-?(0|[1-9][0-9]*)([.][0-9]+)?([eE][+-]?[0-9]+)?");
    private final String text;
    private int index;

    private BoundedJson(String text) {
        this.text = text;
    }

    public static Object parse(String text) {
        BoundedJson reader = new BoundedJson(text);
        reader.skipWhitespace();
        Object value = reader.readValue();
        reader.skipWhitespace();
        if (reader.index != reader.text.length()) throw new IllegalArgumentException("Trailing JSON content");
        return value;
    }

    private int depth;
    private Object readValue() {
        if (++depth > 32) throw new IllegalArgumentException("JSON nesting limit");
        try { return value(); }
        finally { depth--; }
    }

    private Object value() {
        char character = text.charAt(index);
        if (character == '{') return readObject();
        if (character == '[') return readArray();
        if (character == '"') return readString();
        if (character == 't') { expect("true"); return Boolean.TRUE; }
        if (character == 'f') { expect("false"); return Boolean.FALSE; }
        if (character == 'n') { expect("null"); return null; }
        return readNumber();
    }

    private Map<String, Object> readObject() {
        expect("{");
        Map<String, Object> object = new java.util.LinkedHashMap<String, Object>();
        skipWhitespace();
        if (peek() == '}') { index++; return object; }
        while (true) {
            skipWhitespace();
            String key = readString();
            skipWhitespace();
            expect(":");
            skipWhitespace();
            if (object.containsKey(key)) throw new IllegalArgumentException("Duplicate JSON field");
            object.put(key, readValue());
            skipWhitespace();
            char character = peek();
            index++;
            if (character == '}') return object;
            if (character != ',') throw new IllegalArgumentException("Expected ',' or '}' in object");
        }
    }

    private List<Object> readArray() {
        expect("[");
        List<Object> array = new ArrayList<Object>();
        skipWhitespace();
        if (peek() == ']') { index++; return array; }
        while (true) {
            skipWhitespace();
            array.add(readValue());
            skipWhitespace();
            char character = peek();
            index++;
            if (character == ']') return array;
            if (character != ',') throw new IllegalArgumentException("Expected ',' or ']' in array");
        }
    }

    private String readString() {
        expect("\"");
        StringBuilder value = new StringBuilder();
        while (true) {
            char character = text.charAt(index++);
            if (character == '"') return value.toString();
            if (character != '\\') {
                if (character < 32) throw new IllegalArgumentException("Control character");
                value.append(character);
                continue;
            }
            char escape = text.charAt(index++);
            if ("\\\"/bfnrtu".indexOf(escape) < 0) throw new IllegalArgumentException("Invalid escape");
            if (escape == 'u') {
                for (int i = 0; i < 4; i++)
                    if (Character.digit(text.charAt(index + i), 16) < 0) throw new IllegalArgumentException("Invalid escape");
                int codePoint = Integer.parseInt(text.substring(index, index + 4), 16);
                index += 4;
                value.append((char) codePoint);
            } else {
                value.append(escape == 'n' ? '\n' : escape == 'r' ? '\r' : escape == 't' ? '\t'
                        : escape == 'b' ? '\b' : escape == 'f' ? '\f' : escape);
            }
        }
    }

    private Object readNumber() {
        int start = index;
        while (index < text.length()) {
            char character = text.charAt(index);
            if ((character >= '0' && character <= '9') || character == '-' || character == '+'
                    || character == '.' || character == 'e' || character == 'E') index++;
            else break;
        }
        if (start == index) throw new IllegalArgumentException("Expected a JSON value");
        String literal = text.substring(start, index);
        if (!NUMBER.matcher(literal).matches()) throw new IllegalArgumentException("Invalid number");
        if (literal.indexOf('.') < 0 && literal.indexOf('e') < 0 && literal.indexOf('E') < 0) {
            try {
                return Long.valueOf(literal);
            } catch (NumberFormatException overflow) {
                return Double.valueOf(literal);
            }
        }
        return Double.valueOf(literal);
    }

    private void expect(String literal) {
        if (!text.startsWith(literal, index)) throw new IllegalArgumentException("Expected '" + literal + "'");
        index += literal.length();
    }

    private char peek() {
        if (index >= text.length()) throw new IllegalArgumentException("Unexpected end of JSON");
        return text.charAt(index);
    }

    private void skipWhitespace() {
        while (index < text.length()) {
            char character = text.charAt(index);
            if (character == ' ' || character == '\n' || character == '\r' || character == '\t') index++;
            else break;
        }
    }

}
