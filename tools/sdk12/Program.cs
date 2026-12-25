using System.Text;
using System.Text.Json;
using CliffFormat;

Console.InputEncoding = new UTF8Encoding(false, true);
Console.OutputEncoding = new UTF8Encoding(false);
while (Console.ReadLine() is { } line)
{
    var text = JsonSerializer.Deserialize<string>(line)!;
    var doc = Cliff.Parse(text);
    var issues = Cliff.Validate(doc).Where(i => i.Severity == CliffSeverity.Error).ToList();
    if (issues.Count > 0) throw new InvalidDataException(string.Join(", ", issues));
    var entries = new List<object?[]>();
    CliffEntry? last = null;
    foreach (var group in doc.Groups)
    foreach (var entry in group.Entries)
    {
        var fields = doc.Resolve(group, entry);
        entries.Add([group.Path, entry.Id, entry.Source, entry.Target, entry.Status, fields.Format,
            fields.Type, fields.Context, fields.Emotion, fields.MaxWidth]);
        last = entry;
    }
    string original = Cliff.Serialize(doc);
    last!.Source += " [v2]";
    string edited = Cliff.Serialize(doc);
    if (Cliff.Serialize(Cliff.Parse(edited)) != edited) throw new InvalidDataException("Unstable edit");
    Console.WriteLine(JsonSerializer.Serialize(new { entries, original, edited }));
}
