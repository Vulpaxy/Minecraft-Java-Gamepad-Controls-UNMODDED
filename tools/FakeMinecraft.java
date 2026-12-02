// A stand-in "Minecraft" window for testing the mapper without the real game.
// It's a javaw.exe window titled "Minecraft 1.21.4 (controller test)" that
// shows and logs every key / mouse event it receives.
//
// Run (any Java 11+ that includes the compiler, e.g. the Minecraft launcher's
// java-runtime-epsilon):   javaw FakeMinecraft.java [logfile]
import javax.swing.*;
import java.awt.*;
import java.awt.event.*;
import java.io.*;
import java.util.*;

public class FakeMinecraft {
    static PrintWriter log;
    static DefaultListModel<String> model = new DefaultListModel<>();
    static Set<String> held = new TreeSet<>();
    static JLabel heldLabel = new JLabel(" ");
    static Point lastMouse;
    static long moved = 0;

    static void ev(String s) {
        String line = System.currentTimeMillis() + " " + s;
        if (log != null) { log.println(line); log.flush(); }
        SwingUtilities.invokeLater(() -> {
            model.add(0, s);
            if (model.size() > 300) model.remove(300);
            heldLabel.setText("Held: " + held + "   mouse moved: " + moved + " px");
        });
    }

    public static void main(String[] a) throws Exception {
        if (a.length > 0) log = new PrintWriter(new FileWriter(a[0], false));
        JFrame f = new JFrame("Minecraft 1.21.4 (controller test)");
        f.setDefaultCloseOperation(JFrame.EXIT_ON_CLOSE);
        JList<String> list = new JList<>(model);
        list.setFocusable(false);
        JPanel p = new JPanel(new BorderLayout());
        heldLabel.setFont(heldLabel.getFont().deriveFont(16f));
        p.add(heldLabel, BorderLayout.NORTH);
        p.add(new JScrollPane(list), BorderLayout.CENTER);
        f.setContentPane(p);
        f.setSize(700, 500);
        f.setLocation(80, 80);
        KeyAdapter ka = new KeyAdapter() {
            public void keyPressed(KeyEvent e) {
                String k = KeyEvent.getKeyText(e.getKeyCode()) + loc(e);
                if (held.add(k)) ev("KEY_DOWN " + k);
            }
            public void keyReleased(KeyEvent e) {
                String k = KeyEvent.getKeyText(e.getKeyCode()) + loc(e);
                held.remove(k); ev("KEY_UP " + k);
            }
        };
        MouseAdapter ma = new MouseAdapter() {
            public void mousePressed(MouseEvent e) { held.add("Mouse" + e.getButton()); ev("MOUSE_DOWN " + e.getButton()); }
            public void mouseReleased(MouseEvent e) { held.remove("Mouse" + e.getButton()); ev("MOUSE_UP " + e.getButton()); }
            public void mouseWheelMoved(MouseWheelEvent e) { ev("WHEEL " + e.getWheelRotation()); }
            public void mouseMoved(MouseEvent e) { move(e); }
            public void mouseDragged(MouseEvent e) { move(e); }
            void move(MouseEvent e) {
                Point q = e.getLocationOnScreen();
                if (lastMouse != null) moved += Math.abs(q.x - lastMouse.x) + Math.abs(q.y - lastMouse.y);
                lastMouse = q;
                heldLabel.setText("Held: " + held + "   mouse moved: " + moved + " px");
                if (log != null) { log.println(System.currentTimeMillis() + " MOVE " + q.x + " " + q.y); log.flush(); }
            }
        };
        f.addKeyListener(ka);
        list.addMouseListener(ma); list.addMouseMotionListener(ma); list.addMouseWheelListener(ma);
        p.addMouseListener(ma); p.addMouseMotionListener(ma); p.addMouseWheelListener(ma);
        f.setFocusTraversalKeysEnabled(false);
        f.setVisible(true);
        ev("READY");
    }

    static String loc(KeyEvent e) {
        switch (e.getKeyLocation()) {
            case KeyEvent.KEY_LOCATION_LEFT: return "(L)";
            case KeyEvent.KEY_LOCATION_RIGHT: return "(R)";
            default: return "";
        }
    }
}
