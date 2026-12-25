import com.ibm.icu.text.MessageFormat;
import com.ibm.icu.text.MessagePattern;
import com.ibm.icu.util.VersionInfo;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.Base64;
import java.util.Locale;
import java.util.Set;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Independent ICU4J 78.1 static and en-US style compilation probe for MF1. */
public final class MessageProbe {
    private static final Set<String> SIMPLE = Set.of(
        "number", "date", "time", "spellout", "ordinal", "duration");

    private static String check(String text) {
        try {
            var mode = MessagePattern.ApostropheMode.DOUBLE_OPTIONAL;
            var pattern = new MessagePattern(mode).parse(text);
            for (int i = 0; i < pattern.countParts(); i++) {
                var part = pattern.getPart(i);
                if (part.getType() == MessagePattern.Part.Type.ARG_TYPE &&
                    !SIMPLE.contains(pattern.getSubstring(part).toLowerCase(Locale.ROOT))) {
                    return "message.model";
                }
            }
            try {
                new MessageFormat("", Locale.US).applyPattern(text, mode);
                return "valid compiled";
            } catch (IllegalArgumentException error) {
                return "valid fail";
            }
        } catch (IllegalArgumentException error) {
            return "message.syntax";
        }
    }

    public static void main(String[] args) throws Exception {
        var version = VersionInfo.ICU_VERSION;
        if (version.getMajor() != 78 || version.getMinor() != 1) {
            throw new IllegalStateException("Expected ICU4J 78.1, found " + version);
        }
        var input = new BufferedReader(new InputStreamReader(System.in, UTF_8));
        for (String line; (line = input.readLine()) != null;) {
            System.out.println(check(new String(Base64.getDecoder().decode(line), UTF_8)));
        }
    }
}
