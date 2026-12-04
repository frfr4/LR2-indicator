import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.file.Path;
import com.lmt.lib.bms.bemusic.*;

public class Teach {
    public static void main(String[] args) throws Exception {
        var input = new BufferedReader(new InputStreamReader(System.in));
        String line;
        while ((line=input.readLine())!=null) {
            String[] row=line.split("\t");
            try {
                var content=BeMusic.loadContentFrom(Path.of(row[1]),1L,false);
                var chart=BeMusicChartBuilder.createChart(content);
                var header=BeMusicHeader.of(content);
                if (chart.getNoteCount()!=Integer.parseInt(row[2])) {
                    System.out.println(row[0]+"\tcount"); continue;
                }
                var stats=new BeMusicStatisticsBuilder(header,chart)
                    .setNoteLayout(BeMusicNoteLayout.SP_REGULAR)
                    .addRating(BeMusicRatingType.tendencies()).statistics();
                var result=new StringBuilder(row[0]);
                for (var type: new BeMusicRatingType[]{BeMusicRatingType.COMPLEX,BeMusicRatingType.POWER,
                        BeMusicRatingType.RHYTHM, BeMusicRatingType.SCRATCH, BeMusicRatingType.HOLDING,
                        BeMusicRatingType.GIMMICK}) result.append("\t").append(stats.getRating(type));
                System.out.println(result);
            } catch (Exception e) {
                System.out.println(row[0]+"\tparse:"+e.getClass().getSimpleName());
            }
        }
    }
}
