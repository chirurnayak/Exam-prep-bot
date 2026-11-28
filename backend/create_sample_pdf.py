import fitz  # PyMuPDF
from pathlib import Path

def generate_sample_pdf():
    output_dir = Path("sample_materials")
    output_dir.mkdir(exist_ok=True)
    pdf_path = output_dir / "Class10_Science_Chapter6_LifeProcesses.pdf"

    doc = fitz.open()

    # Page 1: Nutrition & Photosynthesis
    page1 = doc.new_page()
    rect1 = fitz.Rect(50, 50, 550, 780)
    text1 = """NCERT CLASS 10 SCIENCE - CHAPTER 6: LIFE PROCESSES

1. What are Life Processes?
The maintenance functions of living organisms must go on even when they are not doing anything particular. The processes which together perform this maintenance job are called life processes. Since these maintenance processes are needed to prevent damage and break-down, energy is needed for them. This energy comes from outside the body of the individual organism in the form of food.

2. Autotrophic Nutrition
Carbon and energy requirements of the autotrophic organism are fulfilled by photosynthesis. It is the process by which autotrophs take in substances from the outside and convert them into stored forms of energy. This material is taken in the form of carbon dioxide and water which is converted into carbohydrates in the presence of sunlight and chlorophyll.

Chemical Equation for Photosynthesis:
6CO2 + 12H2O --(Chlorophyll + Sunlight)--> C6H12O6 + 6O2 + 6H2O

The following events occur during photosynthesis:
(i) Absorption of light energy by chlorophyll.
(ii) Conversion of light energy to chemical energy and splitting of water molecules into hydrogen and oxygen.
(iii) Reduction of carbon dioxide to carbohydrates.
These steps need not take place one immediately after the other. For example, desert plants take up carbon dioxide at night and prepare an intermediate which is acted upon by the energy absorbed by the chlorophyll during the day.
"""
    page1.insert_textbox(rect1, text1, fontsize=11, fontname="helv", color=(0.1, 0.1, 0.15))

    # Page 2: Respiration
    page2 = doc.new_page()
    rect2 = fitz.Rect(50, 50, 550, 780)
    text2 = """NCERT CLASS 10 SCIENCE - CHAPTER 6: LIFE PROCESSES (Page 2)

3. Respiration
The process of acquiring oxygen from outside the body, and to use it in the process of break-down of food sources for cellular needs, is what we call respiration.

Breakdown of Glucose by Various Pathways:
The first step is the breakdown of glucose, a six-carbon molecule, into a three-carbon molecule called pyruvate. This process takes place in the cytoplasm.
Further, the pyruvate may be converted into ethanol and carbon dioxide. This process takes place in yeast during fermentation. Since this process takes place in the absence of oxygen, it is called anaerobic respiration.

Breakdown of pyruvate using oxygen takes place in the mitochondria. This process breaks up the three-carbon pyruvate molecule to give three molecules of carbon dioxide and water. The release of energy in this aerobic process is a lot greater than in the anaerobic process.

Sometimes, when there is a lack of oxygen in our muscle cells, another pathway for the breakdown of pyruvate is taken. Here the pyruvate is converted into lactic acid which is also a three-carbon molecule. This build-up of lactic acid in our muscles during sudden physical activity causes cramps.

ATP (Adenosine Triphosphate):
ATP is the energy currency for most cellular processes. The energy released during the process of respiration is used to make an ATP molecule from ADP and inorganic phosphate.
"""
    page2.insert_textbox(rect2, text2, fontsize=11, fontname="helv", color=(0.1, 0.1, 0.15))

    # Page 3: Transportation and Excretion
    page3 = doc.new_page()
    rect3 = fitz.Rect(50, 50, 550, 780)
    text3 = """NCERT CLASS 10 SCIENCE - CHAPTER 6: LIFE PROCESSES (Page 3)

4. Transportation in Human Beings
Our heart is a muscular organ which is as big as our fist. Because both oxygen and carbon dioxide have to be transported by the blood, the heart has different chambers to prevent the oxygen-rich blood from mixing with the blood containing carbon dioxide.
The carbon dioxide-rich blood has to reach the lungs for the carbon dioxide to be removed, and the oxygenated blood from the lungs has to be brought back to the heart. This oxygen-rich blood is then pumped to the rest of the body.
Fish have only two chambers to their hearts, and the blood is pumped to the gills, is oxygenated there, and passes directly to the rest of the body. In humans, blood goes through the heart twice during each cycle. This is known as double circulation.

5. Excretion in Human Beings
The excretory system of human beings includes a pair of kidneys, a pair of ureters, a urinary bladder and a urethra. Kidneys are located in the abdomen, one on either side of the backbone. Urine produced in the kidneys passes through the ureters into the urinary bladder where it is stored until it is released through the urethra.
Each kidney has large numbers of filtration units called nephrons packed close together.
"""
    page3.insert_textbox(rect3, text3, fontsize=11, fontname="helv", color=(0.1, 0.1, 0.15))

    doc.save(str(pdf_path))
    doc.close()
    print(f"Sample PDF created successfully at: {pdf_path}")

if __name__ == "__main__":
    generate_sample_pdf()
